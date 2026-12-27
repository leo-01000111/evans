"""
The command window.
===================
A transcript above, one input line below. History on ↑/↓, Shift+Return for
a continuation line. Completions pop up as a name is typed (Up/Down pick,
Tab or Return accept, Escape closes — ↑/↓ are the popup's while it shows);
Tab completes on demand, Ctrl+Space lists everything that fits.

What is typed is MATLAB (Python still runs; see ``Interpreter.command``).

The input is a single line by default rather than a free-form editor, because
a REPL's value is that Return means "run this now". Multi-line blocks are
still possible — Shift+Return extends the buffer; a MATLAB ``for`` or ``if``
keeps it open until its ``end``, a Python line ending in ``:`` until the body
is entered; Escape drops it — but the common case stays one keystroke.
"""

from __future__ import annotations

import re
from contextlib import contextmanager
from pathlib import Path

from PySide6.QtCore import QEvent, QEventLoop, QObject, Qt, Signal
from PySide6.QtGui import QKeyEvent, QKeySequence, QTextCursor
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ...console.interpreter import BUSY, Interpreter, Result
from ...console.matlab import incomplete
from ...console.mfile import read_m
from .. import keys, theme
from ..code.completion import code_request, completion_candidates
from ..code.popup import CompletionController

PROMPT = ">> "
CONTINUATION = ".. "
#: The prompt while the debugger is paused, as MATLAB writes it.
DEBUG_PROMPT = "K>> "

#: What the empty input line says, and what it says inside an open bracket
#: or block.
HINT = "G = tf(1, [1 2 1])       — help lists the commands"
HINT_UNFINISHED = "Not finished yet: close it, or press Esc to cancel"


def _interrupts(event: QKeyEvent) -> bool:
    """
    Copy's key (Ctrl+C, ⌘C on a Mac), or on a Mac also Control-C itself:
    what MATLAB and Terminal stop with there. Qt calls the Mac's Control key
    Meta.
    """
    if event.matches(QKeySequence.Copy):
        return True
    return (keys.is_mac() and event.key() == Qt.Key_C
            and event.modifiers() == Qt.MetaModifier)


class _InputLine(QLineEdit):
    """One line of input, with history and completion."""

    submitted = Signal(str)
    continued = Signal(str)
    history_move = Signal(int)
    complete = Signal()
    #: Ctrl+C with nothing selected.
    interrupt = Signal()
    #: Escape, which drops an unfinished block.
    cancelled = Signal()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        # While the completion popup shows, its controller (an event filter)
        # takes the keys it needs before they get here.
        key = event.key()
        if _interrupts(event) and not self.hasSelectedText():
            self.interrupt.emit()
            return
        if key in (Qt.Key_Return, Qt.Key_Enter):
            text = self.text()
            if event.modifiers() & Qt.ShiftModifier:
                self.continued.emit(text)
            else:
                self.submitted.emit(text)
            return
        if key == Qt.Key_Up:
            self.history_move.emit(-1)
            return
        if key == Qt.Key_Down:
            self.history_move.emit(+1)
            return
        if key == Qt.Key_Tab:
            self.complete.emit()
            return
        if key == Qt.Key_Escape:
            self.cancelled.emit()
            return
        super().keyPressEvent(event)

    def event(self, event) -> bool:
        # Tab would otherwise move the focus before keyPressEvent sees it.
        if event.type() == QEvent.KeyPress and event.key() == Qt.Key_Tab:
            self.keyPressEvent(event)
            return True
        return super().event(event)


class _CopyOrInterrupt(QObject):
    """Ctrl+C in the transcript: copy a selection, else interrupt."""

    def __init__(self, transcript: QPlainTextEdit, interrupt) -> None:
        super().__init__(transcript)
        self._transcript = transcript
        self._interrupt = interrupt

    def eventFilter(self, obj, event) -> bool:        # noqa: N802 (Qt API)
        if event.type() == QEvent.KeyPress and _interrupts(event) \
                and not self._transcript.textCursor().hasSelection():
            self._interrupt()
            return True
        return False


class ConsoleWidget(QWidget):
    """Transcript plus prompt."""

    #: Something ran; the workspace browser listens for this.
    executed = Signal(object)              # Result
    #: User code started (True) or finished (False) running.
    running_changed = Signal(bool)
    #: Stop, or Ctrl+C while something runs.
    stop_requested = Signal()

    #: True while a model's setup script runs. Its figures must not pull the
    #: Console page forward: the user is working on the model.
    in_model_script = False

    def __init__(self, interpreter: Interpreter | None = None,
                 parent=None) -> None:
        super().__init__(parent)
        self.interpreter = interpreter or Interpreter()
        self._history_index = 0
        self._pending: list[str] = []
        #: While ``input`` waits: its event loop and the line typed.
        self._reader: tuple[QEventLoop, list[str]] | None = None
        #: Where ``.m`` files are completed from; the script's folder.
        self.folder: Path | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(2)

        self._transcript = QPlainTextEdit()
        self._transcript.setReadOnly(True)
        self._transcript.setAccessibleName("Console output")
        self._transcript.setFont(theme.data_font(10))
        self._transcript.setMaximumBlockCount(5000)
        self._transcript.installEventFilter(
            _CopyOrInterrupt(self._transcript, self._interrupt))
        layout.addWidget(self._transcript, stretch=1)

        row = QHBoxLayout()
        self._prompt = QLabel(PROMPT)
        self._prompt.setFont(theme.data_font(10))
        row.addWidget(self._prompt)
        self._input = _InputLine()
        self._input.setFont(theme.data_font(10))
        self._input.setPlaceholderText(HINT)
        self._input.setAccessibleName("Command line")
        self._input.submitted.connect(self._submit)
        self._input.continued.connect(self._extend)
        self._input.history_move.connect(self._recall)
        self._input.complete.connect(self._complete)
        self._input.interrupt.connect(self._interrupt)
        self._input.cancelled.connect(self._cancel)
        self._completer = CompletionController(self._input, self.request)
        row.addWidget(self._input, stretch=1)
        # Sized by its label, like the workspace's "Clear all": a pixel cap
        # does not know the button font is the wide uppercase sign face.
        stop = QPushButton("Stop")
        stop.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        stop.setToolTip(keys.label("Interrupt what is running (Ctrl+C here "
                                   "with nothing selected, or Shift+F5)"))
        stop.setEnabled(False)
        stop.clicked.connect(self.stop_requested)
        row.addWidget(stop)
        self._stop_button = stop
        clear = QPushButton("Clear")
        clear.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        clear.clicked.connect(self.clear_transcript)
        row.addWidget(clear)
        self._clear_button = clear
        layout.addLayout(row)

        self._log: list[tuple[str, str]] = []
        self._restyle()
        theme.notifier().changed.connect(self._restyle)
        self._banner()

    def _restyle(self, *_args) -> None:
        """
        Surface background, and the transcript's colours re-read per theme.

        Echoed text carries its colour as inline HTML, so a theme switch has
        to replay the log to recolour what is already on screen.
        """
        t = theme.tokens()
        self._transcript.setStyleSheet(
            f"QPlainTextEdit {{ background: {t.surface}; color: {t.ink};"
            f" border: 2px solid {t.ink_muted}; }}")
        self._prompt.setStyleSheet(f"color: {self._prompt_colour()};")
        self._input.setStyleSheet(
            f"QLineEdit {{ background: {t.surface}; color: {t.ink};"
            f" border: 2px solid {t.ink_muted}; padding: 3px 6px; }}"
            f"QLineEdit:focus {{ border-color: {t.edge}; }}")
        if self._log:
            self._transcript.clear()
            for text, kind in self._log:
                self._paint(text, kind)

    @staticmethod
    def _prompt_colour() -> str:
        t = theme.tokens()
        return t.signal if t.is_night else t.ink

    # ── running ─────────────────────────────────────────────────

    @property
    def busy(self) -> bool:
        """User code is running and not paused: the prompt must wait."""
        tracer = self.interpreter.tracer
        return tracer.running and tracer.paused is None

    @contextmanager
    def running(self):
        """Mark a run, for the Stop button and anyone listening."""
        outermost = not self.interpreter.tracer.running
        if outermost:
            self._stop_button.setEnabled(True)
            self.running_changed.emit(True)
        try:
            yield
        finally:
            if outermost:
                self._stop_button.setEnabled(False)
                self.running_changed.emit(False)

    def _interrupt(self) -> None:
        if self.interpreter.tracer.running:
            self.stop_requested.emit()

    def set_debugging(self, paused: bool) -> None:
        """The ``K>>`` prompt while the debugger holds a paused frame."""
        if not self._pending:
            self._prompt.setText(DEBUG_PROMPT if paused else PROMPT)
        self._stop_button.setEnabled(self.interpreter.tracer.running)

    def _busy_note(self) -> None:
        self.note(keys.label(
            "Busy — Stop (or Ctrl+C) interrupts what is running."))

    def read_line(self, prompt: str) -> str | None:
        """
        ``input`` and ``keyboard``: show ``prompt`` and wait for a line.

        The next Return is the answer, not a command. Stop abandons the wait
        with the interrupt a run gets anywhere else.
        """
        from ...console.tracer import Interrupted
        loop = QEventLoop()
        self._reader = (loop, [])
        old = self._prompt.text()
        self._prompt.setText(prompt)
        self._input.clear()
        self._input.setFocus()
        self.stop_requested.connect(loop.quit)
        try:
            loop.exec()
        finally:
            self.stop_requested.disconnect(loop.quit)
            self._prompt.setText(old)
            _, answer = self._reader
            self._reader = None
        if not answer:
            raise Interrupted(None)
        return answer[0]

    def _submit(self, text: str) -> None:
        if self._reader is not None:
            loop, answer = self._reader
            answer.append(text)
            self._echo(self._prompt.text() + text, "prompt")
            self._input.clear()
            loop.quit()
            return
        if self.busy:
            self._busy_note()
            return
        source = "\n".join(self._pending + [text])
        # A MATLAB block runs once its 'end' arrives, a bracket once it
        # closes; a Python block opener (a trailing ':') waits for its body.
        if incomplete(source) or (not self._pending
                                  and text.rstrip().endswith(":")):
            self._extend(text)
            return
        echoed = bool(self._pending)
        if echoed:
            self._echo(CONTINUATION + text, "prompt")
        self._input.clear()
        self._end_block()
        self.execute(source, echoed=echoed)

    def _extend(self, text: str) -> None:
        self._echo((CONTINUATION if self._pending else self._prompt.text())
                   + text, "prompt")
        self._pending.append(text)
        self._input.clear()
        self._prompt.setText(CONTINUATION)
        self._input.setPlaceholderText(HINT_UNFINISHED)

    def _end_block(self) -> None:
        self._pending = []
        self._input.setPlaceholderText(HINT)
        self._prompt.setText(DEBUG_PROMPT if self.interpreter.tracer.paused
                             else PROMPT)

    def _cancel(self) -> None:
        """Escape: drop the lines of an unfinished block."""
        if self._pending:
            self._end_block()
            self._input.clear()
            self.note("(block cancelled)")

    def execute(self, source: str, *, echoed: bool = False) -> Result:
        """
        Run a command and show what it produced.

        While a script is paused in the debugger, the command runs in the
        paused scope. While something runs (and is not paused) it is refused:
        the event loop turns during a run, so Return can arrive mid-script.
        """
        if self.busy:
            self._busy_note()
            return Result(source, error=BUSY)
        paused = self.interpreter.tracer.paused is not None
        if not echoed:
            first = DEBUG_PROMPT if paused else PROMPT
            self._echo("\n".join(
                (CONTINUATION if i else first) + line
                for i, line in enumerate(source.splitlines())), "prompt")
        with self.running():
            result = self.interpreter.command(source)
        shown = result.display()
        if shown:
            self._echo(shown, "error" if result.error else "output")
        self._history_index = len(self.interpreter.history)
        self.executed.emit(result)
        return result

    def run_script(self, source: str, language: str = "auto", *,
                   debuggable: bool = False) -> list[Result]:
        """
        Run a whole script, echoing each statement as it finishes — not at
        the end, so a long run shows its progress (and what Stop cut short).
        """
        if self.busy:
            self._busy_note()
            return []

        def show(result: Result) -> None:
            self._echo(PROMPT + result.source.strip("\n").splitlines()[0]
                       + (" …" if "\n" in result.source.strip("\n") else ""),
                       "prompt")
            shown = result.display()
            if shown:
                self._echo(shown, "error" if result.error else "output")

        with self.running():
            results = self.interpreter.run_script(
                source, language, on_result=show, debuggable=debuggable)
        self.executed.emit(results[-1] if results else None)
        return results

    def run_model_script(self, path, label: str):
        """
        Run a model's ``.m`` script in the workspace, echoed here under its
        name (``label`` says when: "on open", "before the run").

        Returns ``(message, line)`` if it failed, else None. The current
        folder is left as the user had it: a model opening is not a ``cd``.
        """
        path = Path(path)
        if self.busy:
            self._busy_note()
            return "the console is busy running something else", None
        try:
            source = read_m(path)
        except UnicodeDecodeError:
            return "it is not a text file", None
        except OSError as exc:
            return f"cannot read it: {exc}", None
        self.note(f"Model script {path.name} ({label})")

        def show(result: Result) -> None:
            shown = result.display()
            if shown:
                self._echo(shown, "error" if result.error else "output")

        runtime = self.interpreter._matlab_runtime()
        folder, cwd = runtime.script_folder, runtime._cwd
        self.in_model_script = True
        try:
            with self.running():
                results = self.interpreter.run_matlab(
                    source, str(path.parent), on_result=show)
        finally:
            self.in_model_script = False
            runtime.script_folder, runtime._cwd = folder, cwd
        self.executed.emit(results[-1] if results else None)
        failed = next((r for r in results if r.error), None)
        if failed is None:
            return None
        where = f", line {failed.line}" if failed.line else ""
        self._echo(f"… in model script {path.name}{where}", "error")
        message = failed.error.strip().splitlines()[0]
        message = re.sub(r"^Error( in line \d+)?:\s*", "", message)
        return message, failed.line

    def show_output(self, text: str) -> None:
        """Printed output from code that has not finished (a paused run)."""
        if text.strip():
            self._echo(text.rstrip("\n"), "output")

    # ── transcript ──────────────────────────────────────────────

    @staticmethod
    def _colour(kind: str) -> str:
        """Prompt marker: signal on Night, ink on Day. Errors in hold_ink."""
        t = theme.tokens()
        return {"prompt": ConsoleWidget._prompt_colour(), "output": t.ink,
                "error": t.hold_ink, "note": t.ink_muted}[kind]

    def _echo(self, text: str, kind: str = "output") -> None:
        self._log.append((text, kind))
        del self._log[:-5000]
        self._paint(text, kind)

    def _paint(self, text: str, kind: str) -> None:
        cursor = self._transcript.textCursor()
        cursor.movePosition(QTextCursor.End)
        cursor.insertHtml(
            f'<pre style="color:{self._colour(kind)};margin:0;'
            f'font-family:{theme.MONO}">{_escape(text)}</pre>')
        cursor.insertBlock()
        self._transcript.setTextCursor(cursor)
        self._transcript.ensureCursorVisible()

    def clear_transcript(self) -> None:
        self._transcript.clear()
        self._log.clear()
        self._banner()

    def note(self, text: str) -> None:
        """A muted line from the app itself, not from anything that ran."""
        self._echo(text, "note")

    def _banner(self) -> None:
        self._echo(
            "Evans console: runs MATLAB code. (Python works here too.)\n"
            "help lists the commands.  's' is the Laplace variable.\n",
            "note")

    # ── history and completion ──────────────────────────────────

    def _recall(self, direction: int) -> None:
        history = self.interpreter.history
        if not history:
            return
        self._history_index = max(0, min(len(history),
                                         self._history_index + direction))
        self._input.setText(history[self._history_index]
                            if self._history_index < len(history) else "")
        self._input.setCursorPosition(len(self._input.text()))

    def candidates(self, prefix: str) -> list[str]:
        """What Tab offers for ``prefix`` at this prompt."""
        return completion_candidates(prefix, self.interpreter,
                                     folder=self.folder, language="console")

    def request(self, before: str):
        """What the popup offers after ``before``: Python, MATLAB's names."""
        return code_request(before, "console", self.interpreter, self.folder)

    @property
    def completer(self) -> CompletionController:
        return self._completer

    def _complete(self) -> None:
        """
        One match is filled in; several open a popup to choose from. With
        no word before the cursor, Tab indents (a block's body, say).
        """
        if not self._completer.complete():
            self._input.insert("    ")

    def focus_input(self) -> None:
        self._input.setFocus()

    def set_input(self, text: str) -> None:
        """Put ``text`` at the prompt, cursor at its end, without running it."""
        self._input.setText(text)
        self._input.setCursorPosition(len(text))
        self._history_index = len(self.interpreter.history)

    def input_text(self) -> str:
        return self._input.text()


def _escape(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;"))
