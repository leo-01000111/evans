"""
*Connect OpenRouter*: the user signs in on OpenRouter's own page in their
browser and allows Evans, and Evans gets a key that belongs to them.

OpenRouter's OAuth with PKCE. Evans makes a secret, opens the page with the
secret's hash, and waits on a port of this computer for the code the page
sends back; the code and the secret together buy the key. Evans never sees the
account's password, and a code caught by another program is worth nothing
without the secret. :class:`Connection` is one attempt.
"""

from __future__ import annotations

import base64
import hashlib
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

from .client import API_BASE, APP_HEADERS, TIMEOUT, AssistantError, _network_error

AUTH_URL = "https://openrouter.ai/auth"
#: Seconds. A new account takes a while to make, and the code lasts ten minutes.
WAIT = 600.0

_PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width"><title>Evans</title>
<style>body{{font:18px system-ui,sans-serif;background:#17181b;color:#f5f5f2;
display:grid;place-items:center;min-height:90vh}}main{{border:2px solid #f5c518;
padding:2rem;max-width:28rem}}</style><main><h1>{title}</h1><p>{text}</p></main>"""


class Connection:
    """
    One attempt to connect. Open :attr:`url` in the browser, then call
    :meth:`wait` on a thread. :meth:`cancel` ends the wait from any thread.
    """

    def __init__(self, *, transport: httpx.BaseTransport | None = None,
                 base_url: str = API_BASE, wait: float = WAIT) -> None:
        self._transport = transport
        self._base = base_url.rstrip("/")
        self._limit = wait
        self._verifier = _b64(secrets.token_bytes(32))
        self._state = _b64(secrets.token_bytes(16))
        self._code: str | None = None
        self._refused = False
        self._cancelled = threading.Event()
        try:
            self._server = HTTPServer(("127.0.0.1", 0), self._handler())
        except OSError:
            raise AssistantError("Evans could not open a port on this computer "
                                 "to hear back from the browser.", "network") from None
        self._server.timeout = 0.25
        port = self._server.server_address[1]
        self.url = AUTH_URL + "?" + urlencode({
            "callback_url": f"http://localhost:{port}/connected",
            "code_challenge": _b64(hashlib.sha256(self._verifier.encode()).digest()),
            "code_challenge_method": "S256",
            "state": self._state,
            "key_label": "Evans",
        })

    def __repr__(self) -> str:
        return "Connection()"

    def cancel(self) -> None:
        self._cancelled.set()

    def close(self) -> None:
        """Give the port back when :meth:`wait` was never called."""
        self._server.server_close()

    def wait(self) -> str | None:
        """The key; ``None`` when cancelled. Raises :class:`AssistantError`."""
        end = time.monotonic() + self._limit
        try:
            while self._code is None and not self._refused:
                if self._cancelled.is_set():
                    return None
                if time.monotonic() > end:
                    raise AssistantError("The browser did not come back. Press "
                                         "Connect to try again.", "auth")
                self._server.handle_request()
        finally:
            self._server.server_close()
        if self._refused:
            raise AssistantError("OpenRouter was not connected: access was "
                                 "not allowed.", "auth")
        key = self._exchange()
        return None if self._cancelled.is_set() else key

    def _exchange(self) -> str:
        try:
            with httpx.Client(timeout=TIMEOUT, transport=self._transport,
                              headers=APP_HEADERS) as http:
                answer = http.post(f"{self._base}/auth/keys", json={
                    "code": self._code,
                    "code_verifier": self._verifier,
                    "code_challenge_method": "S256",
                })
        except httpx.HTTPError as exc:
            raise _network_error(exc) from None
        try:
            key = answer.json()["key"] if answer.status_code == 200 else None
        except (ValueError, KeyError, TypeError):
            key = None
        if not isinstance(key, str) or not key.strip():
            raise AssistantError("OpenRouter did not give Evans a key "
                                 f"({answer.status_code}). Press Connect to try "
                                 "again.", "auth")
        return key.strip()

    def _handler(self) -> type[BaseHTTPRequestHandler]:
        connection = self

        class Handler(BaseHTTPRequestHandler):
            timeout = 5                # a silent caller does not hold the port

            def do_GET(self) -> None:                # noqa: N802 (http.server)
                address = urlsplit(self.path)
                sent = parse_qs(address.query)
                if address.path != "/connected":
                    self.send_error(404)
                    return
                code = sent.get("code", [""])[0]
                state = sent.get("state", [""])[0]
                if code and secrets.compare_digest(
                        state.encode(), connection._state.encode()):
                    connection._code = code
                    self._say("Evans has heard back",
                              "You can close this page and go back to Evans.")
                elif code:
                    # Not from the page Evans opened.
                    self.send_error(400)
                else:
                    connection._refused = True
                    self._say("Not connected", "Evans was not given access. "
                              "You can close this page.")

            def _say(self, title: str, text: str) -> None:
                body = _PAGE.format(title=title, text=text).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Referrer-Policy", "no-referrer")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args) -> None:
                """Nothing: the address holds the code."""

        return Handler


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
