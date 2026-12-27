"""
Cedric, the assistant: a question box, a short conversation, and proposals
that do nothing until the user says so.

What a question is about comes from a :class:`~.sources.Source` — the
console, the showing script tab or the current live cell — set with
:meth:`AssistantPanel.set_source`. The floating *Ask Cedric* button
(:mod:`.ask_float`) hands the panel a context of its own through
:meth:`AssistantPanel.request`: asked at once (Explain, Fix this error) or
attached to the next question (Ask…).

A proposed edit is shown as a diff of the code that was sent against the
model's replacement; Apply replaces that code in one undo step, and refuses
if the code has changed since. A proposed command is shown with Run (emits
:attr:`AssistantPanel.run_command`), Copy to console (emits
:attr:`AssistantPanel.paste_command`) and Dismiss. Nothing runs by itself.

Without a key the panel offers *Connect OpenRouter*, which signs in through
the browser and keeps the key in the system's password store
(:mod:`evans.assistant.keystore`). ``OPENROUTER_API_KEY`` works too and comes
first. The key is never typed in here and never in Evans's settings.
"""

from __future__ import annotations

import html
import sys
import threading
from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from ...assistant import client as orc
from ...assistant import context as ctx
from ...assistant import keystore, protocol
from ...assistant.client import AssistantError, Client, ModelInfo
from ...assistant.connect import Connection
from ...assistant.context import Context
from ...assistant.protocol import Command, Edit, History, StaleEdit, Text
from ...console.interpreter import BUSY, Result
from .. import persist, theme
from ..cedric import CedricMark
from ..design import ElidedCombo
from ..links import markdown_html, open_link
from .ask_float import ASK, QUESTIONS
from .sources import Source

#: Where the chosen model is remembered. Only the model's id is stored;
#: the key never is.
MODEL_KEY = "assistant/model"

KEY_URL = "https://openrouter.ai/keys"


#: Where the key is kept, as the setup card says it.
KEPT = {"win32": "The key is kept in Windows Credential Manager.",
        "darwin": "The key is kept in your Mac's keychain."}.get(
            sys.platform, "The key lasts until you close Evans.")


def saved_key() -> str | None:
    """The key *Connect OpenRouter* saved. A function of its own so that the
    tests never see the developer's."""
    return keystore.load()


def windows_user_key() -> str | None:
    """
    ``OPENROUTER_API_KEY`` as saved for the user on Windows, if it is.

    A variable set with ``setx`` (or in System Properties) only reaches
    processes started afterwards. Reading the user's saved environment lets
    *Check again* find a key set while Evans was open. Read-only.
    """
    if sys.platform != "win32":
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            value, _ = winreg.QueryValueEx(key, orc.ENV_KEY)
        return str(value).strip() or None
    except OSError:
        return None


# ──────────────────────────────────────────────────────────────
#  The panel
# ──────────────────────────────────────────────────────────────

class _Bridge(QObject):
    """Carries a worker thread's news to the GUI thread (queued signals)."""
    text = Signal(int, str)            # request, piece of the reply
    done = Signal(int, object)         # request, Reply or AssistantError
    models = Signal(object)            # list[ModelInfo] or AssistantError
    allowance = Signal(object)         # Allowance, None or AssistantError
    #: The Connection, and (key, whether it was saved), None or AssistantError.
    connected = Signal(object, object)


class AssistantPanel(QWidget):
    """Cedric: header, conversation, question box."""

    #: The user pressed See console on a command that ran.
    show_console = Signal()
    #: The user pressed Copy to console: put it in the console's input.
    paste_command = Signal(str)

    def __init__(self, parent: QWidget | None = None, *,
                 client_factory: Callable[[str | None], Client] = Client,
                 key_reader: Callable[[], str | None] = orc.api_key,
                 connector: Callable[[], Connection] = Connection,
                 store=keystore) -> None:
        super().__init__(parent)
        #: Runs a proposed command and returns its ``Result``; the window
        #: sets it to the console's.
        self.runner: Callable[[str], Result] | None = None
        self._client_factory = client_factory
        self._key_reader = key_reader
        self._key: str | None = None
        self._connector = connector
        self._store = store
        #: The attempt to connect in progress, and the key it brought.
        self._connection: Connection | None = None
        self._connected_key: str | None = None
        self._source: Source | None = None
        self._history = History()
        self._request = 0                  # the id of the request in flight
        self._cancel: threading.Event | None = None
        #: Each listed model's ``reasoning`` setting, by id.
        self._reasoning: dict[str, dict | None] = {}
        self._reply_label: QLabel | None = None
        self._reply_text = ""
        #: The question in flight: (question, its context, its source).
        self._asked: tuple[str, Context, Source | None] | None = None
        #: A context attached by *Ask…*, for the next question.
        self._pinned: tuple[Context, Source | None] | None = None
        self._loaded = False
        self._looked = False               # in the Mac's keychain

        self._bridge = _Bridge(self)
        self._bridge.text.connect(self._on_text)
        self._bridge.done.connect(self._on_done)
        self._bridge.models.connect(self._on_models)
        self._bridge.allowance.connect(self._on_allowance)
        self._bridge.connected.connect(self._on_connected)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        self._header = QWidget()
        header = QHBoxLayout(self._header)
        header.setContentsMargins(0, 0, 0, 0)
        self.mark = CedricMark()
        header.addWidget(self.mark)
        self._model_box = ElidedCombo()
        self._model_box.setToolTip("Free models on OpenRouter right now")
        self._model_box.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self._model_box.setMinimumContentsLength(14)
        # It gives way first: at the side panel's usual width the row was
        # wider than the panel, and Clear and Ask were cut off.
        self._model_box.setMinimumWidth(80)
        self._model_box.activated.connect(self._on_model_chosen)
        header.addWidget(self._model_box, stretch=1)
        self._clear_button = QPushButton("Clear")
        self._clear_button.setToolTip("Forget the conversation")
        self._clear_button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self._clear_button.clicked.connect(self.clear)
        header.addWidget(self._clear_button)
        layout.addWidget(self._header)

        self._allowance = QLabel("")
        self._allowance.setWordWrap(True)      # an error can be longer
        self._allowance.setFont(theme.label_font(8))
        self._allowance.setStyleSheet("color: palette(mid);")
        account = QHBoxLayout()
        account.addWidget(self._allowance, stretch=1)
        self._disconnect_button = QToolButton()
        self._disconnect_button.setText("Disconnect")
        self._disconnect_button.setToolTip("Forget the OpenRouter key")
        self._disconnect_button.clicked.connect(self.disconnect_account)
        account.addWidget(self._disconnect_button)
        layout.addLayout(account)

        self._stack = QStackedWidget()
        self._setup = self._build_setup()
        self._stack.addWidget(self._setup)
        self._stack.addWidget(self._build_conversation())
        layout.addWidget(self._stack, stretch=1)

        self._doubt = QLabel("Numbers: trust Evans, not Cedric.")
        self._doubt.setWordWrap(True)
        self._doubt.setFont(theme.label_font(8))
        self._doubt.setStyleSheet("color: palette(mid);")
        layout.addWidget(self._doubt)

        self._sends = QLabel("")
        self._sends.setWordWrap(True)
        self._sends.setFont(theme.label_font(8))
        self._sends.setStyleSheet("color: palette(mid);")
        layout.addWidget(self._sends)

        # What *Ask…* attached, until the next question takes it (or ×).
        self._chip = QFrame()
        self._chip.setProperty("hp", "panel")
        chip = QHBoxLayout(self._chip)
        chip.setContentsMargins(6, 2, 2, 2)
        self._chip_label = QLabel("")
        self._chip_label.setWordWrap(True)
        self._chip_label.setFont(theme.label_font(8))
        chip.addWidget(self._chip_label, stretch=1)
        unpin = QToolButton()
        unpin.setText("×")
        unpin.setToolTip("Don't send this with the question")
        unpin.clicked.connect(self.unpin)
        chip.addWidget(unpin)
        self._chip.hide()
        layout.addWidget(self._chip)

        self._ask_row = QWidget()
        ask = QHBoxLayout(self._ask_row)
        ask.setContentsMargins(0, 0, 0, 0)
        self._input = QPlainTextEdit()
        self._input.setPlaceholderText(
            "Ask Cedric…  (Enter sends, Shift+Enter for a new line)")
        self._input.installEventFilter(self)
        self._input.setFixedHeight(64)
        ask.addWidget(self._input, stretch=1)
        self._send_button = QPushButton("Ask")
        self._send_button.setProperty("role", "primary")
        self._send_button.clicked.connect(self._send_or_stop)
        ask.addWidget(self._send_button, alignment=Qt.AlignBottom)
        layout.addWidget(self._ask_row)

        self.check_key()

    # ── the key ───────────────────────────────────────────────

    def _build_setup(self) -> QWidget:
        card = QFrame()
        card.setProperty("hp", "panel")
        box = QVBoxLayout(card)
        title = QLabel("Set up Cedric")
        title.setFont(theme.title_font(11))
        box.addWidget(title)
        what = QLabel(
            "<p>Cedric answers with a free model on OpenRouter, which needs a "
            "free account there (18 or older, by its terms). Evans opens "
            "OpenRouter in your browser: sign in, allow Evans and come back "
            "here.</p>"
            f"<p>{KEPT} Each question sends the selected code (or the "
            "current %% section or cell, or what is typed at the prompt), "
            "your variables' names, types and sizes, and the last error, to "
            "OpenRouter and the model's host. A question about a loop also "
            "sends its transfer functions, one about a model sends the "
            "diagram with its values, and one about console output sends "
            "what you selected. Some free models may train on what they "
            "get. Free models allow 50 questions a day.</p>")
        what.setWordWrap(True)
        what.setTextFormat(Qt.RichText)
        box.addWidget(what)
        self._connect_button = QPushButton("Connect OpenRouter")
        self._connect_button.setProperty("role", "primary")
        self._connect_button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self._connect_button.clicked.connect(self.connect_account)
        box.addWidget(self._connect_button)
        self._setup_note = QLabel("")
        self._setup_note.setWordWrap(True)
        self._setup_note.linkActivated.connect(open_link)
        box.addWidget(self._setup_note)
        own = QLabel(f"A key you already have can go in the environment "
                     f"variable <code>{orc.ENV_KEY}</code> instead.")
        own.setTextFormat(Qt.RichText)
        own.setWordWrap(True)
        box.addWidget(own)
        again = QPushButton("Check again")
        again.setProperty("role", "secondary")
        again.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        again.clicked.connect(self.check_key)
        box.addWidget(again)
        box.addStretch()
        return card

    def connect_account(self) -> None:
        """Connect OpenRouter through the browser; pressed again, give up."""
        if self._connection is not None:
            self._connection.cancel()
            self._end_connecting("")
            return
        try:
            connection = self._connector()
        except AssistantError as exc:
            self._setup_note.setText(html.escape(str(exc)))
            return
        if not open_link(connection.url):
            connection.close()
            self._setup_note.setText("Evans could not open your browser.")
            return
        self._connection = connection
        self._connect_button.setText("Cancel")
        self._setup_note.setText("Waiting for you in the browser…")

        def work() -> None:
            try:
                key = connection.wait()
                result = (key, self._store.save(key)) if key else None
            except AssistantError as exc:
                result = exc
            if isValid(self._bridge):
                self._bridge.connected.emit(connection, result)

        self._in_background(work)

    def _end_connecting(self, note: str) -> None:
        self._connection = None
        self._connect_button.setText("Connect OpenRouter")
        self._setup_note.setText(note)

    def _on_connected(self, connection: object, result: object) -> None:
        if connection is not self._connection:
            if isinstance(result, tuple):  # given up at the last moment
                self._store.forget()
            return
        self._end_connecting(html.escape(str(result))
                             if isinstance(result, AssistantError) else "")
        if not isinstance(result, tuple):
            return
        self._connected_key, saved = result
        self.check_key()
        if not saved and keystore.available():
            self._sends.setText("The key could not be saved, so it lasts until "
                                "you close Evans.")

    def disconnect_account(self) -> None:
        """Forget the key that *Connect OpenRouter* brought."""
        self.stop()
        self._connected_key = None
        gone = self._store.forget()
        self._loaded = False
        self.check_key()
        self._setup_note.setText(
            ("Evans has forgotten the key. " if gone else
             "Evans could not remove the saved key. ")
            + f"It still exists at <a href='{KEY_URL}'>openrouter.ai/keys</a>, "
              "where you can delete it.")

    def check_key(self) -> bool:
        """Look for the key again; show the conversation if there is one."""
        own = self._key_reader is orc.api_key       # not a test's
        self._key = self._key_reader() or (windows_user_key() if own else None)
        yours = bool(self._key)
        if not yours:
            self._key = self._connected_key
            # A locked keychain asks for its password, so on a Mac it is only
            # opened once the panel is seen.
            if self._key is None and own and (sys.platform != "darwin"
                                              or self.isVisible()):
                self._key = saved_key()
        have = bool(self._key)
        self._disconnect_button.setVisible(have and not yours)
        self._stack.setCurrentIndex(1 if have else 0)
        self._input.setEnabled(have)
        self._send_button.setEnabled(have)
        self._model_box.setEnabled(have)
        for widget in (self._header, self._allowance, self._doubt,
                       self._sends, self._ask_row):
            widget.setVisible(have)
        self._chip.setVisible(have and self._pinned is not None)
        if have:
            if self.isVisible():
                self._load()
        else:
            self._allowance.setText("")
            if self.sender() is not None:
                self._setup_note.setText(f"{orc.ENV_KEY} is not set.")
        return have

    def showEvent(self, event) -> None:            # noqa: N802 (Qt API)
        super().showEvent(event)
        if self._key:
            self._load()
        elif sys.platform == "darwin" and not self._looked:
            self._looked = True
            self.check_key()

    def _load(self) -> None:
        """
        The model list and the day's allowance, once, when first seen.

        Not at construction: a hidden panel (most launches) never touches
        the network.
        """
        if self._loaded:
            return
        self._loaded = True
        self._load_models()
        self._load_allowance()

    @property
    def has_key(self) -> bool:
        return bool(self._key)

    def _client(self) -> Client:
        return self._client_factory(self._key)

    # ── where the questions are about ─────────────────────────

    def set_source(self, source: Source | None) -> None:
        """What the next question is about (the showing Console tab)."""
        self._source = source

    def source(self) -> Source | None:
        return self._source

    def request(self, context: Context, source: Source | None,
                action: str) -> bool:
        """
        The floating button's choice: Explain or Fix asks at once with
        ``context``; Ask… attaches it to the next question. While a reply
        is still coming, Explain and Fix attach and fill in the question
        instead, for the user to send. Returns whether a request went out.
        """
        if action == ASK or self.busy or not self._key:
            self.pin(context, source)
            if action in QUESTIONS:
                self._input.setPlainText(QUESTIONS[action])
            self._input.setFocus()
            return False
        return self.ask(QUESTIONS[action], context=context, source=source)

    def pin(self, context: Context, source: Source | None) -> None:
        """Attach ``context`` to the next question, shown as a chip."""
        self._pinned = (context, source)
        self._chip_label.setText(f"About: {context.summary()}")
        self._chip.setVisible(bool(self._key))

    def pin_result(self, command: str, output: str) -> None:
        """Attach what a command printed to the next question, beside what
        the workspace in view sends anyway."""
        source = self._source.resolve() if self._source is not None else None
        context = source.context() if source is not None \
            else ctx.build("console")
        shown = ctx.build("console", attachment=f"{command}\n{output}")
        self.pin(replace(context, attachment=shown.attachment), source)
        self._input.setFocus()

    def unpin(self) -> None:
        self._pinned = None
        self._chip.hide()

    @property
    def pinned(self) -> Context | None:
        return self._pinned[0] if self._pinned else None

    # ── the conversation ──────────────────────────────────────

    def _build_conversation(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        holder = QWidget()
        self._log = QVBoxLayout(holder)
        self._log.setContentsMargins(0, 0, 0, 0)
        self._log.setSpacing(6)
        self._log.addStretch()
        scroll.setWidget(holder)
        self._scroll = scroll
        return scroll

    def _append(self, widget: QWidget) -> None:
        self._log.insertWidget(self._log.count() - 1, widget)
        QTimer.singleShot(0, self, self._scroll_to_end)

    def _scroll_to_end(self) -> None:
        bar = self._scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def clear(self) -> None:
        """Forget the conversation (and stop a reply in progress)."""
        self.stop()
        self._history.clear()
        while self._log.count() > 1:
            _drop(self._log.takeAt(0).widget())
        self._sends.setText("")

    def cards(self) -> list[QWidget]:
        """The conversation's widgets, oldest first (for tests)."""
        return [self._log.itemAt(i).widget() for i in range(self._log.count() - 1)]

    # ── asking ────────────────────────────────────────────────

    @property
    def busy(self) -> bool:
        return self._cancel is not None

    def eventFilter(self, obj, event) -> bool:     # noqa: N802 (Qt API)
        """Enter sends, as in a chat; Shift+Enter starts a new line."""
        if obj is self._input and event.type() == QEvent.KeyPress \
                and event.key() in (Qt.Key_Return, Qt.Key_Enter) \
                and not event.modifiers() & Qt.ShiftModifier:
            self._send_or_stop()
            return True
        return super().eventFilter(obj, event)

    def _send_or_stop(self) -> None:
        if self.busy:
            self.stop()
        else:
            self.ask(self._input.toPlainText())

    def ask(self, question: str, *, context: Context | None = None,
            source: Source | None = None) -> bool:
        """
        Send ``question``: with ``context`` if given, else with what *Ask…*
        attached, else with the current source's context.
        """
        question = question.strip()
        if not question or self.busy or not self._key:
            return False
        model = self.model()
        if not model:
            self._append(_note("No free model is available yet — the list "
                               "is still loading, or could not be fetched.",
                               error=True))
            return False
        if context is None and self._pinned is not None:
            context, source = self._pinned
        elif context is None:
            source = self._source.resolve() if self._source is not None else None
            context = source.context() if source is not None \
                else ctx.build("console")
        self.unpin()
        messages = protocol.messages(context, question, self._history)

        self._input.clear()
        self._sends.setText(f"Sent: {context.summary()}")
        self._append(_question(question, context))
        self._append(_speaker("Cedric"))
        self._reply_label = _reply_label()
        self._reply_text = ""
        self._append(self._reply_label)
        self._asked = (question, context, source)
        self.mark.set_swimming(True)

        self._request += 1
        request = self._request
        cancel = threading.Event()
        self._cancel = cancel
        self._send_button.setText("Stop")
        self._send_button.setProperty("role", "danger")
        _restyle(self._send_button)

        client = self._client()
        bridge = self._bridge
        reasoning = self._reasoning.get(model)

        def work() -> None:
            try:
                result = client.stream(
                    model, messages, cancel=cancel, reasoning=reasoning,
                    on_text=lambda piece: bridge.text.emit(request, piece))
            except AssistantError as exc:
                result = exc
            except Exception as exc:          # noqa: BLE001 - never kill the thread silently
                result = AssistantError(f"Unexpected failure: {type(exc).__name__}")
            bridge.done.emit(request, result)

        self._in_background(work)
        return True

    def stop(self) -> None:
        """Stop the reply in progress; what arrived so far stays."""
        if self._cancel is None:
            return
        self._cancel.set()
        self._finish_request()
        if self._reply_label is not None:
            self._reply_label.setText(self._reply_text + "\n\n[stopped]")
        self._reply_label = None
        self._asked = None

    def _finish_request(self) -> None:
        self.mark.set_swimming(False)
        self._cancel = None
        self._request += 1                 # late news from the old one is ignored
        self._send_button.setText("Ask")
        self._send_button.setProperty("role", "primary")
        _restyle(self._send_button)

    def _on_text(self, request: int, piece: str) -> None:
        if request != self._request or self._reply_label is None:
            return
        self._reply_text += piece
        self._reply_label.setText(self._reply_text)

    def _on_done(self, request: int, result: object) -> None:
        if request != self._request:
            return
        label, asked = self._reply_label, self._asked
        self._finish_request()
        self._reply_label = None
        self._asked = None
        if label is not None:
            self._log.removeWidget(label)
            _drop(label)
        if isinstance(result, AssistantError):
            self._append(_note(str(result), error=True))
            if result.kind == "rate_limit":
                self._load_allowance()
            return
        question, context, source = asked
        for part in protocol.parse(result.text):
            self._append(self._part_widget(part, context, source))
        if result.cut_off:
            self._append(_note("The answer was cut off at its length limit. "
                               "Ask for the rest, or for a shorter answer.",
                               error=True))
        self._history.add(question, result.text)
        self._load_allowance()

    def _part_widget(self, part, context: Context,
                     source: Source | None) -> QWidget:
        if isinstance(part, Edit):
            return EditCard(part, context, source, self)
        if isinstance(part, Command):
            return CommandCard(part, self)
        return _prose(part.text if isinstance(part, Text) else str(part))

    # ── models and allowance ──────────────────────────────────

    def model(self) -> str | None:
        data = self._model_box.currentData()
        return str(data) if data else None

    def _load_models(self) -> None:
        if self._model_box.count():
            return
        self._model_box.addItem("Loading free models…", None)
        client, bridge = self._client(), self._bridge

        def work() -> None:
            try:
                result = client.free_models()
            except AssistantError as exc:
                result = exc
            except Exception as exc:          # noqa: BLE001
                result = AssistantError(f"Unexpected failure: {type(exc).__name__}")
            bridge.models.emit(result)

        self._in_background(work)

    def _on_models(self, result: object) -> None:
        self._model_box.clear()
        if isinstance(result, AssistantError):
            self._model_box.addItem("Model list unavailable", None)
            self._append(_note(str(result), error=True))
            return
        models: list[ModelInfo] = result
        self._reasoning = {m.id: m.reasoning for m in models}
        wanted = persist.settings().value(MODEL_KEY, orc.DEFAULT_MODEL)
        chosen = orc.pick_model(models, str(wanted) if wanted else None)
        for m in models:
            self._model_box.addItem(m.name, m.id)
            self._model_box.setItemData(self._model_box.count() - 1,
                                        m.id, Qt.ToolTipRole)
        if chosen:
            self._model_box.setCurrentIndex(self._model_box.findData(chosen))
        if not models:
            self._model_box.addItem("No free models offered", None)

    def _on_model_chosen(self, index: int) -> None:
        model = self._model_box.itemData(index)
        if model:
            persist.settings().setValue(MODEL_KEY, model)

    def _load_allowance(self) -> None:
        client, bridge = self._client(), self._bridge

        def work() -> None:
            try:
                result = client.allowance()
            except AssistantError as exc:
                result = exc
            except Exception:                 # noqa: BLE001
                result = None
            bridge.allowance.emit(result)

        self._in_background(work)

    def _on_allowance(self, result: object) -> None:
        if isinstance(result, orc.Allowance):
            self._allowance.setText(
                f"{result.remaining} of {result.limit} left today")
            self._allowance.setToolTip("Questions to free models")
        elif isinstance(result, AssistantError) and result.kind == "auth":
            self._allowance.setText(str(result))
        else:
            self._allowance.setText("")

    # ── threads ───────────────────────────────────────────────

    def _in_background(self, work: Callable[[], None]) -> None:
        """Run ``work`` on a thread. A method so tests can run it in line."""
        threading.Thread(target=work, name="evans-assistant", daemon=True).start()


# ──────────────────────────────────────────────────────────────
#  Conversation pieces
# ──────────────────────────────────────────────────────────────

def _drop(widget: QWidget | None) -> None:
    """Take a widget off screen now and delete it later (a removed but
    still visible child would go on painting where it was)."""
    if widget is not None:
        widget.hide()
        widget.deleteLater()


def _restyle(widget: QWidget) -> None:
    """Re-read the stylesheet after a dynamic property changed."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def _prose(text: str) -> QLabel:
    """A reply's text. A model wrote it, so it shows no pictures, which
    could be fetched from anywhere, and opens web links only."""
    label = QLabel(markdown_html(text))
    label.setTextFormat(Qt.RichText)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextBrowserInteraction)
    label.linkActivated.connect(open_link)
    return label


def _speaker(name: str) -> QLabel:
    label = QLabel(f"<b>{html.escape(name)}</b>")
    label.setTextFormat(Qt.RichText)
    return label


def _reply_label() -> QLabel:
    label = QLabel("…")
    label.setTextFormat(Qt.PlainText)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return label


def question_style(t: theme.Tokens) -> str:
    """
    The user's question: on a tinted band with a 2 px accent rule at its
    left. The tint is the accent over the panel's own surface, so it follows
    both themes without a token of its own. The reply stays plain ink.
    """
    from ..theme_qt import mix
    return (f"QLabel#cedricQuestion {{ background: "
            f"{mix(t.surface, t.signal, 0.14)}; color: {t.ink}; "
            f"border-left: 2px solid {t.signal}; padding: 4px 6px; }}")


def _question_html(question: str, context: Context, t: theme.Tokens) -> str:
    return (
        f"<span style='color: {t.ink}; font-size: small; "
        f"letter-spacing: 1px'><b>YOU</b></span> "
        f"<span style='color: {t.ink_muted}; font-size: small'>"
        f"· with {html.escape(context.summary())}</span><br>"
        f"{html.escape(question).replace(chr(10), '<br>')}")


def _question(question: str, context: Context) -> QLabel:
    t = theme.tokens()
    label = QLabel(_question_html(question, context, t))
    label.setObjectName("cedricQuestion")
    label.setTextFormat(Qt.RichText)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextSelectableByMouse)
    label.setStyleSheet(question_style(t))
    # Re-dressed when the theme changes: the colours are baked in above.
    from .. import iconset
    def dress(w: QLabel) -> None:
        now = theme.tokens()
        w.setStyleSheet(question_style(now))
        w.setText(_question_html(question, context, now))

    iconset.on_theme_change(label, dress)
    return label


def _note(text: str, *, error: bool = False) -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.PlainText)
    label.setWordWrap(True)
    if error:
        label.setStyleSheet(f"color: {theme.tokens().hold_ink};")
    return label


#: Between two far-apart changes in one diff.
GAP = "⋯"


def diff_lines(original: str, replacement: str) -> list[str]:
    """
    The diff as the card shows it: changed lines in red and green with
    their context, and none of a unified diff's file and hunk headers —
    a gap mark stands between hunks instead.
    """
    out: list[str] = []
    for line in protocol.diff(original, replacement):
        if line.startswith(("---", "+++")):
            continue
        if line.startswith("@@"):
            if out:
                out.append(GAP)
            continue
        out.append(line)
    return out


class _FitText(QTextEdit):
    """Read-only, wrapped, and exactly as tall as its text (up to a cap)."""

    MAX_LINES = 30

    def __init__(self) -> None:
        super().__init__()
        self.setReadOnly(True)
        self.setLineWrapMode(QTextEdit.WidgetWidth)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(4)
        self.document().documentLayout().documentSizeChanged.connect(self._fit)

    def resizeEvent(self, event) -> None:       # noqa: N802 (Qt API)
        super().resizeEvent(event)
        self._fit()

    def _fit(self, *_ignored) -> None:
        cap = self.MAX_LINES * QFontMetrics(self.font()).lineSpacing()
        height = min(self.document().size().height(), cap)
        self.setFixedHeight(int(height) + 2 * self.frameWidth() + 2)


class EditCard(QFrame):
    """A proposed edit: its diff, then Apply or Reject."""

    def __init__(self, edit: Edit, context: Context, source: Source | None,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("hp", "panel")
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.edit, self.context, self.source = edit, context, source
        box = QVBoxLayout(self)
        box.setContentsMargins(6, 6, 6, 6)
        what = {"selection": "the selection", "section": "this section",
                "line": "this line", "cell": "this cell",
                "prompt": "the prompt line",
                "failed": "the code that failed"}.get(context.origin, "the code")
        title = QLabel(f"Proposed edit to {what}")
        title.setFont(theme.label_font(8))
        box.addWidget(title)

        self.view = _FitText()
        self.view.setFont(theme.data_font(8.5))
        self._lines = diff_lines(context.code, edit.code)
        self._render()
        theme.notifier().changed.connect(self._render)
        box.addWidget(self.view)

        row = QHBoxLayout()
        self.apply_button = QPushButton("Apply")
        self.apply_button.setProperty("role", "primary")
        self.apply_button.clicked.connect(self.apply)
        self.reject_button = QPushButton("Reject")
        self.reject_button.clicked.connect(self.reject)
        row.addWidget(self.apply_button)
        row.addWidget(self.reject_button)
        row.addStretch()
        box.addLayout(row)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.hide()
        box.addWidget(self.status)

        if not context.editable or source is None:
            self.apply_button.setEnabled(False)
            self.status.show()
            self.status.setText("Shown for reading: the code it is for was cut "
                                "short, or this place cannot be edited.")
        elif not self._lines:
            self.apply_button.setEnabled(False)
            self.status.show()
            self.status.setText("No change from the code as it is.")

    def _render(self, *_ignored) -> None:
        t = theme.tokens()
        rows = []
        for line in self._lines:
            colour = (t.lamp_go if line.startswith("+")
                      else t.hold_ink if line.startswith("-")
                      else t.ink_muted if line == GAP
                      else t.ink)
            rows.append(f"<span style='color:{colour}'>{html.escape(line) or '&nbsp;'}</span>")
        # Rich text ignores the widget's font: name the mono face outright.
        family = self.view.font().family()
        self.view.setHtml(f"<pre style=\"margin:0; font-family:'{family}'\">"
                          + "\n".join(rows) + "</pre>")

    def apply(self) -> bool:
        try:
            self.source.apply(self.context, self.edit)
        except StaleEdit as exc:
            self.status.show()
            self.status.setText(str(exc))
            self.status.setStyleSheet(f"color: {theme.tokens().hold_ink};")
            return False
        self._settle("Applied — Undo in the editor takes it back.")
        return True

    def reject(self) -> None:
        self._settle("Rejected.")

    def _settle(self, message: str) -> None:
        self.apply_button.setEnabled(False)
        self.reject_button.setEnabled(False)
        self.status.setStyleSheet("")
        self.status.show()
        self.status.setText(message)


class CommandCard(QFrame):
    """A proposed command: Run, Copy to console, or Dismiss."""

    def __init__(self, command: Command, panel: AssistantPanel) -> None:
        super().__init__(panel)
        self.setProperty("hp", "panel")
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.command, self._panel = command, panel
        box = QVBoxLayout(self)
        box.setContentsMargins(6, 6, 6, 6)
        title = QLabel("Proposed command")
        title.setFont(theme.label_font(8))
        box.addWidget(title)
        code = QLabel(command.code)
        code.setTextFormat(Qt.PlainText)
        code.setFont(theme.data_font(9))
        code.setWordWrap(True)
        code.setTextInteractionFlags(Qt.TextSelectableByMouse)
        box.addWidget(code)
        row = QHBoxLayout()
        self.run_button = QPushButton("Run")
        self.run_button.setProperty("role", "primary")
        self.run_button.clicked.connect(self.run)
        self.paste_button = QPushButton("Copy to console")
        self.paste_button.clicked.connect(self.paste)
        self.dismiss_button = QPushButton("Dismiss")
        self.dismiss_button.clicked.connect(self.dismiss)
        for b in (self.run_button, self.paste_button, self.dismiss_button):
            row.addWidget(b)
        row.addStretch()
        box.addLayout(row)
        self.status = QLabel("")
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        self.status.hide()
        box.addWidget(self.status)
        #: What the command printed, or its error.
        self.output = QLabel("")
        self.output.setTextFormat(Qt.PlainText)
        self.output.setFont(theme.data_font(9))
        self.output.setWordWrap(True)
        self.output.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.output.hide()
        box.addWidget(self.output)
        after = QHBoxLayout()
        self.ask_button = QPushButton("Ask about this")
        self.ask_button.setToolTip("Send what it printed with your next "
                                   "question")
        self.ask_button.clicked.connect(self.ask_about)
        self.show_button = QPushButton("See console")
        self.show_button.clicked.connect(panel.show_console)
        for b in (self.ask_button, self.show_button):
            b.hide()
            after.addWidget(b)
        after.addStretch()
        box.addLayout(after)
        self._printed = ""

    def run(self) -> None:
        runner = self._panel.runner
        if runner is None:
            return
        self._settle("Running…")
        result = runner(self.command.code)
        if not isValid(self):               # Clear, while it was running
            return
        if result.error == BUSY:
            for b in (self.run_button, self.paste_button, self.dismiss_button):
                b.setEnabled(True)
            self.status.setText("Not run: the console is busy with something "
                                "else. Try again when it is done.")
            return
        self._printed = result.display()
        self.status.setText("Evans stopped with an error:" if result.error
                            else "Evans answered:" if self._printed
                            else "Ran in the console.")
        if result.error:
            self.output.setStyleSheet(f"color: {theme.tokens().hold_ink};")
        if self._printed:
            self.output.setText(_clip(self._printed))
            self.output.show()
            self.ask_button.show()
        self.show_button.show()

    def ask_about(self) -> None:
        self._panel.pin_result(self.command.code, self._printed)

    def paste(self) -> None:
        self._panel.paste_command.emit(self.command.code)
        self._settle("Copied to the console's input.")

    def dismiss(self) -> None:
        self._settle("Dismissed.")

    def _settle(self, message: str) -> None:
        for b in (self.run_button, self.paste_button, self.dismiss_button):
            b.setEnabled(False)
        self.status.show()
        self.status.setText(message)


#: How many lines of a command's output its card shows; the console has all.
SHOWN_LINES = 20


def _clip(text: str) -> str:
    lines = text.split("\n")
    more = len(lines) - SHOWN_LINES
    if more <= 1:
        return text
    return "\n".join([*lines[:SHOWN_LINES],
                      f"… {more} more lines in the console"])
