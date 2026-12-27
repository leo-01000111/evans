"""
Connecting Cedric to OpenRouter: the sign-in through the browser, and the
system's password store. The browser is an ``httpx`` call to the port Evans
waits on; OpenRouter is an ``httpx.MockTransport``.
"""

import base64
import hashlib
import json
import sys
import threading
import time
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from evans.assistant import keystore
from evans.assistant.client import AssistantError
from evans.assistant.connect import Connection

KEY = "sk-or-v1-not-a-real-key"


class OpenRouter:
    def __init__(self, answer=None):
        self.asked: list[dict] = []
        self.answer = answer or httpx.Response(200, json={"key": KEY})

    def __call__(self, request):
        assert str(request.url) == "https://openrouter.ai/api/v1/auth/keys"
        self.asked.append(json.loads(request.content))
        return self.answer


def connection(router=None, **options) -> Connection:
    return Connection(transport=httpx.MockTransport(router or OpenRouter()), **options)


def sent(c: Connection) -> dict:
    return {k: v[0] for k, v in parse_qs(urlsplit(c.url).query).items()}


def waiting(c: Connection) -> tuple[threading.Thread, list]:
    got: list = []

    def run():
        try:
            got.append(c.wait())
        except AssistantError as exc:
            got.append(exc)

    thread = threading.Thread(target=run)
    thread.start()
    return thread, got


def visit(c: Connection, **query) -> httpx.Response:
    """What the browser does; by 127.0.0.1, as a proxy may see localhost."""
    address = urlsplit(sent(c)["callback_url"])
    return httpx.get(f"http://127.0.0.1:{address.port}{address.path}",
                     params=query, trust_env=False)


def test_the_code_buys_the_key_with_the_secret_behind_the_hash():
    router = OpenRouter()
    c = connection(router)
    thread, got = waiting(c)
    ask = sent(c)
    assert ask["code_challenge_method"] == "S256"
    assert ask["callback_url"].startswith("http://localhost:")
    page = visit(c, code="abc", state=ask["state"])
    thread.join(10)
    assert got == [KEY]
    assert page.status_code == 200 and "go back to Evans" in page.text
    (body,) = router.asked
    hashed = hashlib.sha256(body["code_verifier"].encode()).digest()
    assert body["code"] == "abc"
    assert base64.urlsafe_b64encode(hashed).rstrip(b"=").decode() == ask["code_challenge"]
    assert body["code_verifier"] not in c.url


def test_a_code_without_the_right_state_is_ignored():
    c = connection()
    thread, got = waiting(c)
    assert visit(c, code="forged", state="wrong").status_code == 400
    assert visit(c, code="forged").status_code == 400
    assert not got
    visit(c, code="abc", state=sent(c)["state"])
    thread.join(10)
    assert got == [KEY]


def test_refusing_on_the_page_says_so():
    c = connection()
    thread, got = waiting(c)
    visit(c, error="access_denied")
    thread.join(10)
    assert "not allowed" in str(got[0])


def test_cancelling_ends_the_wait_and_frees_the_port():
    c = connection()
    thread, got = waiting(c)
    c.cancel()
    thread.join(10)
    assert got == [None]
    with pytest.raises(httpx.TransportError):
        visit(c, code="abc", state=sent(c)["state"])


def test_nobody_coming_back_ends_by_itself():
    start = time.monotonic()
    with pytest.raises(AssistantError, match="did not come back"):
        connection(wait=0.1).wait()
    assert time.monotonic() - start < 10


@pytest.mark.parametrize("answer", [
    httpx.Response(403, json={"error": {"message": "Invalid code"}}),
    httpx.Response(200, json={}),
    httpx.Response(200, content=b"<html>"),
])
def test_a_refused_code_is_an_error_without_the_code_in_it(answer):
    c = connection(OpenRouter(answer))
    thread, got = waiting(c)
    visit(c, code="secret-code", state=sent(c)["state"])
    thread.join(10)
    assert isinstance(got[0], AssistantError)
    assert "secret-code" not in str(got[0])


# ── the password store ──────────────────────────────────────────────

SERVICE = "Evans test entry"


@pytest.mark.skipif(sys.platform not in ("win32", "darwin"),
                    reason="no password store Evans uses here")
def test_the_system_keeps_replaces_and_forgets_a_key():
    keystore.forget(SERVICE)
    try:
        assert keystore.load(SERVICE) is None
        assert keystore.save(KEY, SERVICE)
        assert keystore.load(SERVICE) == KEY
        assert keystore.save(KEY + "2", SERVICE)
        assert keystore.load(SERVICE) == KEY + "2"
    finally:
        assert keystore.forget(SERVICE)
    assert keystore.load(SERVICE) is None


@pytest.mark.parametrize("key", ["", "two words", 'a"b', "a\\b", "a\nb", "clé"])
def test_only_something_like_a_key_is_stored(key):
    assert not keystore.save(key, SERVICE)


# ── the panel ───────────────────────────────────────────────────────

class Store:
    def __init__(self, works=True):
        self.key, self.works = None, works

    def save(self, key):
        self.key = key if self.works else None
        return self.works

    def forget(self):
        self.key = None
        return True


class Attempt:
    url = "https://openrouter.ai/auth?x=1"

    def __init__(self, result):
        self.result, self.cancelled = result, False

    def wait(self):
        if isinstance(self.result, Exception):
            raise self.result
        return self.result

    def cancel(self):
        self.cancelled = True

    def close(self):
        pass


@pytest.fixture
def make(monkeypatch):
    from PySide6.QtWidgets import QApplication

    from evans.assistant.client import Client
    from evans.ui.assistant import AssistantPanel, panel

    app = QApplication.instance() or QApplication([])
    opened: list[str] = []
    monkeypatch.setattr(panel, "open_link", lambda url: opened.append(url) or True)
    answers = httpx.MockTransport(lambda r: httpx.Response(200, json={"data": []}))

    def build(result, store):
        later: list = []

        class Held(AssistantPanel):
            def _in_background(self, work):
                later.append(work)

        p = Held(client_factory=lambda k: Client(k, transport=answers),
                 key_reader=lambda: None, connector=lambda: Attempt(result),
                 store=store)
        p.opened, p.later, p.app = opened, later, app
        return p

    return build


def test_connect_opens_the_browser_and_brings_cedric_up(make):
    store = Store()
    panel = make(KEY, store)
    panel._connect_button.click()
    assert panel.opened == [Attempt.url]
    assert panel._connect_button.text() == "Cancel" and not panel.has_key
    panel.later.pop()()
    assert panel.has_key and store.key == KEY
    assert panel._stack.currentIndex() == 1
    assert not panel._disconnect_button.isHidden()
    panel._disconnect_button.click()
    assert not panel.has_key and store.key is None
    assert "openrouter.ai/keys" in panel._setup_note.text()


def test_a_second_press_gives_up_and_a_late_key_is_thrown_away(make):
    store = Store()
    panel = make(KEY, store)
    panel._connect_button.click()
    attempt = panel._connection
    panel._connect_button.click()
    assert attempt.cancelled and panel._connect_button.text() == "Connect OpenRouter"
    panel.later.pop()()
    assert not panel.has_key and store.key is None


def test_a_failure_is_shown_on_the_card(make):
    panel = make(AssistantError("Access was <b>not</b> allowed.", "auth"), Store())
    panel._connect_button.click()
    panel.later.pop()()
    assert not panel.has_key
    assert "&lt;b&gt;not" in panel._setup_note.text()


def test_a_key_of_your_own_comes_first_and_is_not_disconnected():
    from PySide6.QtWidgets import QApplication

    from evans.ui.assistant import AssistantPanel

    QApplication.instance() or QApplication([])
    panel = AssistantPanel(key_reader=lambda: KEY, store=Store())
    assert panel.has_key and panel._disconnect_button.isHidden()
