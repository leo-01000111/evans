"""
The REPL engine.
================
Executes a line (or a block) against a persistent namespace and reports what
happened: printed output, the value of a trailing expression, or a traceback.

Deliberately separate from any widget, so the same engine runs the console,
the script editor and the tests.

The prompt speaks MATLAB: :meth:`Interpreter.command` translates what is
typed, as the Script tab translates a script. Python still runs — a line only
Python means or only Python can read goes to :meth:`Interpreter.run`, which
is plain Python with two MATLAB habits tolerated:

* ``%`` as a comment — rewritten to ``#`` when the line is not valid Python.
* A trailing ``;`` — stripped, and taken to mean "do not echo the value",
  exactly as MATLAB uses it.

``ans`` is bound to the last unassigned result either way.
"""

from __future__ import annotations

import ast
import functools
import io
import os
import re
import traceback
import warnings
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
from typing import Any

import numpy as np

from .api import build_namespace, command_names
from .figures import set_figure_sink
from .matlab import _py_name
from .matlab_runtime import user_name
from .tracer import Interrupted, Tracer, write_back


def _one_edit(method):
    """What one command or script changes in the open model is one redraw of
    the canvas, and one undo step, when it ends."""
    @functools.wraps(method)
    def run(self, *args, **kwargs):
        shown = self.simulink
        if not hasattr(shown, "hold"):
            return method(self, *args, **kwargs)
        shown.hold()
        try:
            return method(self, *args, **kwargs)
        finally:
            shown.settle()
    return run

#: The error of a command refused because something else was running.
BUSY = "Busy: something is already running."


@dataclass
class Result:
    """What one execution produced."""
    source:    str
    output:    str = ""
    value:     Any = None
    has_value: bool = False
    error:     str = ""
    hint:      str = ""
    #: The line of the script (or command) an error or interrupt names.
    line:      int | None = None

    @property
    def ok(self) -> bool:
        return not self.error

    def display(self) -> str:
        """Everything to show, in the order a console shows it."""
        parts = []
        if self.output:
            parts.append(self.output.rstrip("\n"))
        if self.has_value and self.value is not None:
            parts.append(format_value(self.value))
        if self.error:
            parts.append(self.error.rstrip("\n"))
        if self.hint:
            parts.append(self.hint)
        return "\n".join(p for p in parts if p)


class Interpreter:
    """A persistent Python session with the MATLAB vocabulary loaded."""

    def __init__(self, extra: dict[str, Any] | None = None) -> None:
        self.namespace = build_namespace(extra)
        #: The presets, by identity — a MATLAB script may reuse their names.
        self._presets = dict(self.namespace)
        self._commands = command_names()
        self.history: list[str] = []
        #: Show the Python traceback under a MATLAB error (also switched
        #: on by the ``EVANS_DEBUG`` environment variable).
        self.debug_errors = bool(os.environ.get("EVANS_DEBUG"))
        #: Set by the UI: what ``close all`` in a MATLAB script calls.
        self.close_figures = None
        #: Set by the figure area: whether a figure drawn earlier is still
        #: open there. Without it, figures are taken to stay open.
        self.figure_open = None
        #: Set by the figure area: the spec of the selected figure tab (or
        #: None), so ``gcf`` follows a tab the user clicked.
        self.selected_figure = None
        #: Set by the figure area: close the figure drawn from a spec.
        self.close_figure = None
        #: Set by the UI: the folder of the script being run. A MATLAB script
        #: finds its function files (``name.m``) and data files there.
        self.script_folder: str | None = None
        #: Set by the UI: the file of the script being run (``mfilename``).
        self.script_file: str | None = None
        self._matlab = None
        #: Stops and pauses what runs; see :mod:`.tracer`.
        self.tracer = Tracer()
        #: Output of the statement now running, so far (see drain_output).
        self._buffers: list[io.StringIO] = []
        #: Set by the UI: the Model tab, as the Simulink commands see it
        #: (see :class:`evans.ui.sim.sim_tab.CanvasBridge`).
        self.simulink = None
        #: Set by the UI: shows a file in the app, for ``open`` and ``edit``.
        self.open_file = None

    # ── execution ───────────────────────────────────────────────

    def run(self, source: str, *, first_line: int = 1,
            filename: str = "<console>", debuggable: bool = False) -> Result:
        """
        Execute one statement or block.

        ``first_line`` is where ``source`` starts in a script, so line
        numbers (errors, interrupts, breakpoints) are the script's own.
        While the debugger is paused, it runs in the paused frame's scope.
        """
        source = source.rstrip()
        if not source.strip():
            return Result(source)
        self.history.append(source)

        prepared, echo = self._prepare(source)
        result = Result(source)

        try:
            tree = ast.parse(prepared, mode="exec")
        except SyntaxError as exc:
            result.error = f"SyntaxError: {exc.msg}"
            result.hint = _syntax_hint(source, exc)
            if exc.lineno:
                result.line = exc.lineno + first_line - 1
            return result
        if first_line > 1:
            ast.increment_lineno(tree, first_line - 1)

        # A trailing bare expression is evaluated separately so its value can
        # be echoed and bound to `ans`, the way a REPL does.
        body, tail = tree.body, None
        if body and isinstance(body[-1], ast.Expr):
            tail = body.pop()

        paused = self.tracer.paused
        glob = paused.frame.f_globals if paused else self.namespace
        loc = paused.scope if paused else glob
        # Decided now: reading f_locals again would refresh it from the
        # frame and lose what the command assigned before it is written back.
        in_function = loc is not glob
        # Arrays the last run wrote in place may since have been read from
        # outside the console (a plot, the workspace pane): own none of them.
        from .matlab_runtime import disown_all
        disown_all()
        buffer = io.StringIO()
        self._buffers.append(buffer)
        try:
            with self.tracer.active(self.namespace), \
                    redirect_stdout(buffer), redirect_stderr(buffer):
                if body:
                    code = compile(ast.Module(body, []), filename, "exec")
                    self.tracer.watch(code, debuggable=debuggable)
                    exec(code, glob, loc)
                if tail is not None:
                    code = compile(ast.Expression(tail.value), filename,
                                   "eval")
                    self.tracer.watch(code, debuggable=debuggable)
                    value = eval(code, glob, loc)
                    if value is not None:
                        loc["ans"] = value
                    result.value = value
                    result.has_value = echo
        except SystemExit:
            raise
        except Interrupted as exc:
            result.output = buffer.getvalue()
            result.error = str(exc)
            result.line = exc.line if exc.file is None else None
            return result
        except BaseException as exc:                        # noqa: BLE001
            result.output = buffer.getvalue()
            result.error = _format_exception(exc)
            result.hint = _runtime_hint(exc, self.namespace)
            result.line = _traceback_line(exc, filename)
            return result
        finally:
            self._buffers.remove(buffer)
            # Python makes references freely (`b = c`, `d = c[0]`), and the
            # MATLAB side writes cells and structs in place unless they are
            # marked: mark everything Python could have touched.
            from .matlab_runtime import share
            share(*loc.values())
            disown_all()
            if in_function:
                write_back(paused.frame)

        result.output = buffer.getvalue()
        return result

    @_one_edit
    def command(self, source: str) -> Result:
        """
        Run what was typed at the prompt — MATLAB, as the Script tab runs it.

        Python still works: a line that is plainly Python (``import``,
        ``def``, ``**``), or that only Python can read (``x[0]``), runs as
        Python through :meth:`run`. What neither reads is reported in the
        language it looks like.
        """
        from .matlab import (
            MatlabSyntaxError,
            looks_like_matlab,
            plainly_python,
            translate,
        )
        source = source.rstrip()
        if not source.strip():
            return Result(source)
        if plainly_python(source):
            return self.run(source)
        try:
            chunks = translate(source)
        except MatlabSyntaxError as exc:
            if _parses(self._prepare(source)[0]) \
                    or not looks_like_matlab(source):
                return self.run(source)
            self.history.append(source)
            multi = "\n" in source
            dotted = self._dotted_name_message(source.strip())
            if dotted:
                return Result(source, error=dotted, line=exc.line)
            return Result(source, error="Error: " + (str(exc) if multi
                                                     else exc.message),
                          line=exc.line)
        self.history.append(source)
        results: list[Result] = []
        with self.tracer.active(self.namespace):
            self._run_matlab(source, None, results.append, False,
                             chunks=chunks, prompt=True)
        merged = Result(source)
        merged.output = "".join(r.output for r in results)
        for r in results:
            if r.error:
                merged.error, merged.hint, merged.line = r.error, r.hint, \
                    r.line
        return merged

    def evaluate(self, text: str):
        """
        The value of one MATLAB expression in the workspace.

        Nothing is assigned and nothing is printed: this is how a Simulink
        block's ``Kp`` or ``2*pi*f`` is read. The text is parenthesised
        before translation, so it must be one expression; ``a = 1`` or two
        statements are a syntax error rather than a side effect.
        """
        return self._matlab_runtime().evaluate(text)

    def drain_output(self) -> str:
        """
        What the statement now running has printed so far, taken out of its
        result — so a pause can show it before the statement finishes.
        """
        if not self._buffers:
            return ""
        buffer = self._buffers[-1]
        text = buffer.getvalue()
        buffer.seek(0)
        buffer.truncate()
        return text

    @_one_edit
    def run_script(self, source: str, language: str = "auto",
                   folder: str | None = None, *, on_result=None,
                   debuggable: bool = False) -> list[Result]:
        """
        Run a whole script, one top-level statement at a time.

        ``language`` is ``"matlab"``, ``"python"`` or ``"auto"`` — which
        guesses from the text, so a pasted ``.m`` file just runs. ``folder``
        is the script's own folder (else :attr:`script_folder`, else the
        process's): a MATLAB script's current folder.

        Statement by statement rather than in one block so that output appears
        in order and a failure reports *which* line stopped it — running the
        file as a single exec gives one traceback and no partial results.

        ``on_result`` is called with each result as it is produced, so a long
        run shows its progress; ``debuggable`` lets the tracer's breakpoints
        apply (the script editor's runs, not the prompt's).
        """
        from .matlab import looks_like_matlab
        if language == "matlab" or (language == "auto"
                                    and looks_like_matlab(source)):
            return self.run_matlab(source, folder, on_result=on_result,
                                   debuggable=debuggable)
        try:
            tree = ast.parse(source)
        except SyntaxError as exc:
            result = Result(source, error=f"SyntaxError: {exc.msg}",
                            hint=_syntax_hint(source, exc), line=exc.lineno)
            if on_result is not None:
                on_result(result)
            return [result]

        lines = source.splitlines()
        results: list[Result] = []
        with self.tracer.active(self.namespace):
            for first, end in _statement_lines(tree):
                chunk = "\n".join(lines[first - 1:end])
                outcome = self.run(chunk, first_line=first,
                                   filename="<script>", debuggable=debuggable)
                results.append(outcome)
                if on_result is not None:
                    on_result(outcome)
                if outcome.error:
                    break
        return results

    @_one_edit
    def run_matlab(self, source: str, folder: str | None = None, *,
                   on_result=None, debuggable: bool = False) -> list[Result]:
        """
        Translate a MATLAB script and run it, statement by statement.

        Figures are collected while it runs — so ``hold on``, ``title`` and
        ``legend`` can amend a plot already made — and drawn at the end, even
        if a statement fails part-way. Errors name the MATLAB line.
        """
        # One tracer session for the whole run, so a stop requested between
        # two statements still lands.
        with self.tracer.active(self.namespace):
            return self._run_matlab(source, folder, on_result, debuggable)

    def _run_matlab(self, source: str, folder: str | None, on_result,
                    debuggable: bool, *, chunks=None,
                    prompt: bool = False) -> list[Result]:
        """
        ``chunks`` is the translation when the caller has one already;
        ``prompt`` marks a typed command: it runs in the paused scope while
        the debugger holds one, and is already in the history.
        """
        from .matlab import MatlabSyntaxError, translate
        from .matlab_runtime import ScriptReturn, disown_all

        try:
            if chunks is None:
                chunks = translate(source)
        except MatlabSyntaxError as exc:
            lines = source.splitlines()
            text = lines[exc.line - 1].strip() if 0 < exc.line <= len(
                lines) else ""
            message = self._dotted_name_message(text)
            result = Result(text or source,
                            error=message or
                            f"Error: {exc.message} (line {exc.line})",
                            hint=f"  → line {exc.line}:  {text}" if text
                            else "", line=exc.line)
            if on_result is not None:
                on_result(result)
            return [result]

        runtime = self._matlab_runtime()
        runtime.begin(folder or self.script_folder, keep_figures=prompt)
        runtime.script_file = None if prompt else self.script_file
        if prompt:
            self._forget_closed_figures(runtime.figures)
            self._follow_selected_figure(runtime.figures)
        previous = set_figure_sink(lambda spec: runtime.figures.collect(spec))
        line_maps: dict[str, list[int]] = {}
        results: list[Result] = []
        paused = self.tracer.paused if prompt else None
        glob = paused.frame.f_globals if paused else self.namespace
        loc = paused.scope if paused else glob

        def done(result: Result) -> None:
            results.append(result)
            if on_result is not None:
                on_result(result)

        def where(line: int) -> str:
            # One typed line needs no line number; a script or block does.
            return "Error: " if prompt and "\n" not in source \
                else f"Error in line {line}: "

        runtime.running = (line_maps, source.splitlines())
        try:
            for k, chunk in enumerate(chunks):
                filename = f"<matlab:{k}>"
                line_maps[filename] = chunk.lines
                result = Result(chunk.matlab)
                if not chunk.function and not prompt:
                    self.history.append(chunk.matlab)
                buffer = io.StringIO()
                self._buffers.append(buffer)
                # Between chunks the workspace is anyone's to read (the
                # workspace pane, a figure, on_result): arrays written in
                # place before must be copied before they are written again.
                disown_all()
                # A global made at the prompt is assigned there by plain
                # statements: hand the new value to the functions sharing it.
                runtime.sync_workspace_globals()
                try:
                    code = compile(chunk.python, filename, "exec")
                    self.tracer.watch(code, chunk.lines,
                                      debuggable=debuggable,
                                      quiet=chunk.function)
                    # numpy's and python-control's own warnings are not
                    # MATLAB's: they would print Python file paths.
                    with self.tracer.active(self.namespace), \
                            redirect_stdout(buffer), redirect_stderr(buffer), \
                            warnings.catch_warnings(), \
                            np.errstate(all="ignore"):
                        warnings.simplefilter("ignore")
                        exec(code, glob, loc)
                except ScriptReturn:
                    result.output = buffer.getvalue()
                    done(result)
                    break
                except SystemExit:
                    raise
                except Interrupted as exc:
                    result.output = buffer.getvalue()
                    result.error = str(exc)
                    # A line of another file must not tint the script's.
                    result.line = exc.line if exc.file is None else None
                    done(result)
                    break
                except SyntaxError as exc:              # our bug, not theirs
                    result.output = buffer.getvalue()
                    result.error = (f"Error: this line could not be "
                                    f"translated ({exc.msg}).")
                    result.line = chunk.first
                    done(result)
                    break
                except BaseException as exc:            # noqa: BLE001
                    result.output = buffer.getvalue()
                    line = _matlab_line(exc, line_maps) or chunk.first
                    result.error = self._located_error(
                        exc, line, line_maps, runtime, source, where,
                        prompt)
                    result.line = line
                    if not _is_matlab_error(exc):
                        result.hint = _runtime_hint(exc, self.namespace)
                    done(result)
                    break
                finally:
                    disown_all()
                    self._buffers.remove(buffer)
                    if paused is not None and loc is not glob:
                        write_back(paused.frame)
                result.output = buffer.getvalue()
                if not chunk.function:
                    done(result)
        finally:
            set_figure_sink(previous)
            figures = runtime.figures
            if figures.close_requested and self.close_figures is not None:
                self.close_figures()
            for spec in figures.closed:
                if self.close_figure is not None:
                    self.close_figure(spec)
            figures.closed.clear()
            for spec in figures.to_draw():
                previous(spec)
            if self.selected_figure is not None:
                figures.seen = self.selected_figure()
        return results

    def _dotted_name_message(self, text: str) -> str:
        """
        What to say to ``C.3.2`` or ``C.3.2.m``: a script file whose name
        has dots in it cannot be called by name, here or in MATLAB.
        """
        found = re.fullmatch(r"([A-Za-z_]\w*(?:\.\w+)+?)(\.m)?\s*;?", text)
        if not found:
            return ""
        name = found.group(1)
        runtime = self._matlab_runtime()
        if runtime.find_file(name, refresh=True) is None and not any(
                part[0].isdigit() for part in name.split(".")[1:]):
            return ""
        return (f"Error: '{name}' is not a valid MATLAB name, so the file "
                f"{name}.m cannot be run by typing its name. MATLAB cannot "
                f"either: a script's name must be a plain identifier "
                f"(letters, digits and underscores, starting with a "
                f"letter). Rename it, for example {name.replace('.', '_')}"
                f".m, or open it in the editor and press Run.")

    def _located_error(self, exc, line, line_maps, runtime, source, where,
                       prompt) -> str:
        """
        The text of a failed line. A failure inside a function names it, as
        MATLAB does: ``Error using f (line 2)``, the message, then an
        ``Error in`` for each caller, with the line it ran.
        """
        nl = chr(10)
        message = _matlab_message(exc)
        frames = _matlab_frames(exc, line_maps, runtime,
                                source.splitlines())
        if prompt and nl not in source:
            frames = [f for f in frames if f[0] is not None]
        if not any(f[0] is not None for f in frames):
            text = where(line) + message
        else:
            inner = frames[-1]
            word = "using" if _is_matlab_error(exc) else "in"
            parts = [f"Error {word} {_where(*inner[:2])}" + nl + message]
            callers = list(reversed(frames[:-1]))
            k = 0
            while k < len(callers):
                label, mline, src = callers[k]
                same = 1                  # a recursion repeats one call
                while k + same < len(callers) and callers[k + same] == \
                        callers[k]:
                    same += 1
                parts.append(f"Error in {_where(label, mline)}"
                             + (nl + "    " + src if src else "")
                             + (nl + f"    (the same call, {same - 1} more "
                                f"times)" if same > 3 else ""))
                k += same if same > 3 else 1
            text = (nl + nl).join(parts)
        if self.debug_errors:
            text += nl + nl + "".join(traceback.format_exception(
                type(exc), exc, exc.__traceback__)).rstrip()
        return text

    def _forget_closed_figures(self, figures) -> None:
        """
        Drop the figures the user has closed since the last command, so a
        ``title`` or ``hold on`` typed now does not bring one back.
        """
        if self.figure_open is None:
            return
        for spec in list(figures.specs):
            if id(spec) in figures._shown and not self.figure_open(spec):
                figures.forget(spec)

    def _follow_selected_figure(self, figures) -> None:
        """
        If the user picked another figure tab since the last run, make that
        figure current, so ``gcf`` and the next ``title`` mean it.
        """
        if self.selected_figure is None:
            return
        spec = self.selected_figure()
        if spec is not None and spec is not figures.seen and \
                figures.has(spec):
            figures.select_spec(spec, touch=False)

    def _matlab_runtime(self):
        from .matlab_runtime import Runtime
        if self._matlab is None or \
                self.namespace.get("__ml__") is not self._matlab:
            self._matlab = Runtime(self.namespace, base=self._presets,
                                   clear=self.clear)
            self._matlab.tracer = self.tracer
            self._matlab.host = self
            self.namespace["__ml__"] = self._matlab
            if self.project is not None:
                self._apply_project(self._matlab)
        return self._matlab

    # ── the open project ────────────────────────────────────────

    #: The open project's folder and the folders it puts on the path, or
    #: None. Kept here, not only on the runtime, which a ``clear`` can
    #: replace: a new runtime starts in the project as the old one did.
    project: tuple[str, list[str]] | None = None

    def set_project(self, root: str | None, path: list[str] = ()) -> None:
        """Make ``root`` the folder each run starts in (where Evans's own
        folder was) and put ``path`` first on the search path (a project's
        scripts folder); ``None`` undoes both."""
        runtime = self._matlab_runtime()
        if self.project is not None:
            _old_root, old_path = self.project
            runtime.path[:] = [p for p in runtime.path if p not in old_path]
            runtime.project_root = None
        self.project = None
        if root is None:
            return
        self.project = (str(root), [str(p) for p in path])
        self._apply_project(runtime)

    def _apply_project(self, runtime) -> None:
        root, path = self.project
        runtime.project_root = root
        runtime.path[:] = [*path, *(p for p in runtime.path if p not in path)]

    # ── namespace ───────────────────────────────────────────────

    def variables(self) -> dict[str, Any]:
        """
        User variables — the commands and modules are filtered out.

        While the debugger is paused inside a function, that function's
        variables: the workspace shows the scope the prompt evaluates in.
        """
        paused = self.tracer.paused
        scope = paused.scope if paused is not None else self.namespace
        return {
            user_name(name): value for name, value in scope.items()
            if not name.startswith("_")
            and name not in self._commands
            and not _is_module(value)
            and not getattr(value, "_ml_function", False)
        }

    def clear(self, *names: str) -> None:
        """``clear()`` empties the workspace; ``clear('G')`` removes one."""
        if names:
            for name in names:
                self.namespace.pop(name, None)
                self.namespace.pop(_py_name(name), None)
                self._restore_preset(name)
            return
        for name in list(self.variables()):
            self.namespace.pop(_py_name(name), None)
        # A variable named like a preset (``s``, ``pi``) hid it: clearing
        # it brings the preset back.
        for name in list(self._presets):
            self._restore_preset(name)

    def _restore_preset(self, name: str) -> None:
        for key in {name, _py_name(name)}:
            preset = self._presets.get(key)
            if key in self._presets and (
                    key not in self.namespace
                    or (self.namespace[key] is not preset
                        and not key.startswith("_")
                        and not _is_module(self.namespace[key])
                        and not getattr(self.namespace[key], "_ml_function",
                                        False))):
                if not key.startswith("_"):
                    self.namespace[key] = preset

    def completions(self, prefix: str) -> list[str]:
        """Names starting with ``prefix``, commands last."""
        if "." in prefix:
            head, _, tail = prefix.rpartition(".")
            try:
                obj = eval(head, self.namespace)          # noqa: S307
            except Exception:                              # noqa: BLE001
                return []
            return sorted(f"{head}.{a}" for a in dir(obj)
                          if a.startswith(tail) and not a.startswith("_"))
        user = sorted(n for n in self.variables() if n.startswith(prefix))
        commands = sorted(n for n in self._commands if n.startswith(prefix))
        return user + [c for c in commands if c not in user]

    # ── input munging ───────────────────────────────────────────

    def _prepare(self, source: str) -> tuple[str, bool]:
        """
        Apply the two safe MATLAB accommodations.

        Both are unambiguous: a trailing semicolon cannot mean anything else
        in Python, and ``%`` is only rewritten when the text does not already
        parse — so a modulo expression is left alone.
        """
        echo = True
        stripped = source.rstrip()
        if stripped.endswith(";"):
            source, echo = stripped[:-1], False

        if "%" in source and not _parses(source):
            candidate = re.sub(r"(?<![%\w'\"])%(?!\s*[)\]}])", "#", source)
            if _parses(candidate):
                source = candidate
        return source, echo


# ──────────────────────────────────────────────────────────────
#  Formatting and diagnostics
# ──────────────────────────────────────────────────────────────

def format_value(value: Any) -> str:
    """How a result is echoed."""
    import numpy as np

    if isinstance(value, np.ndarray):
        return np.array2string(value, precision=5, suppress_small=True)
    if isinstance(value, dict) and value and all(
            isinstance(k, str) for k in value):
        width = max(len(k) for k in value)
        return "\n".join(f"  {k:<{width}} : {_short(v)}"
                         for k, v in value.items())
    if isinstance(value, float):
        return f"{value:.6g}"
    return str(value)


def _short(value: Any) -> str:
    import numpy as np

    if isinstance(value, float):
        return f"{value:.6g}"
    if isinstance(value, np.ndarray):
        return np.array2string(value, precision=4, suppress_small=True)
    return str(value)


def _format_exception(exc: BaseException) -> str:
    lines = traceback.format_exception_only(type(exc), exc)
    return "".join(lines).strip()


def _parses(source: str) -> bool:
    try:
        ast.parse(source)
        return True
    except SyntaxError:
        return False


#: MATLAB spellings that are *not* rewritten, with what to write instead.
#: Guessing at these would change meaning, so the console explains rather
#: than translates.
_SYNTAX_HINTS = (
    (re.compile(r"\[\s*[-+.\d]+(\s+[-+.\d]+)+\s*\]"),
     "In Python a list needs commas: write [1, 2, 3] rather than [1 2 3]."),
    (re.compile(r"\w\s*\^\s*\w"),
     "Python uses ** for powers: s**2, not s^2. (^ is bitwise XOR here.)"),
    (re.compile(r"\bend\b\s*\]"),
     "Python has no 'end' in an index; use [-1] for the last element."),
    (re.compile(r"^\s*(function|endfunction)\b"),
     "Define a function with 'def name(args):' and an indented body."),
    (re.compile(r"~="),
     "Python writes 'not equal' as !=."),
)


def _statement_lines(tree: ast.Module) -> list[tuple[int, int]]:
    """
    The lines of each top-level statement, decorators included. Statements
    that share a line are one piece, so none of them runs twice.
    """
    pieces: list[tuple[int, int]] = []
    for node in tree.body:
        first = min([node.lineno, *(d.lineno for d in
                     getattr(node, "decorator_list", ()))])
        end = node.end_lineno or node.lineno
        if pieces and first <= pieces[-1][1]:
            pieces[-1] = (pieces[-1][0], max(end, pieces[-1][1]))
        else:
            pieces.append((first, end))
    return pieces


def _syntax_hint(source: str, exc: SyntaxError) -> str:
    for pattern, message in _SYNTAX_HINTS:
        if pattern.search(source):
            return "  → " + message
    return ""


def _runtime_hint(exc: BaseException, namespace: dict[str, Any]) -> str:
    """Point at the likely fix for the mistakes this console invites."""
    if isinstance(exc, NameError):
        missing = re.search(r"name '([^']+)'", str(exc))
        if missing:
            name = missing.group(1)
            close = [n for n in namespace
                     if n.lower() == name.lower() and n != name]
            if close:
                return f"  → did you mean '{close[0]}'? Names are case-sensitive."
            return (f"  → '{name}' is not defined. help lists the "
                    f"available commands.")
    if isinstance(exc, TypeError):
        message = str(exc)
        if "not callable" in message:
            return ("  → Python indexes with [] and calls with (); "
                    "x[0], not x(0).")
        if "^" in message:
            # ``s^2`` is *valid* Python — bitwise XOR — so it fails at run
            # time, not parse time, and the syntax hints never see it.
            return "  → Python uses ** for powers: s**2, not s^2."
    return ""


def _matlab_line(exc: BaseException,
                 line_maps: dict[str, list[int]]) -> int | None:
    """The MATLAB line behind the deepest translated frame of a traceback."""
    found = None
    tb = exc.__traceback__
    while tb is not None:
        name = tb.tb_frame.f_code.co_filename
        if name in line_maps:
            lines = line_maps[name]
            if 0 < tb.tb_lineno <= len(lines):
                found = lines[tb.tb_lineno - 1]
        tb = tb.tb_next
    return found


def _traceback_line(exc: BaseException, filename: str) -> int | None:
    """The line of the deepest frame compiled as ``filename``."""
    found = None
    tb = exc.__traceback__
    while tb is not None:
        if tb.tb_frame.f_code.co_filename == filename:
            found = tb.tb_lineno
        tb = tb.tb_next
    return found


def _is_matlab_error(exc: BaseException) -> bool:
    from .matlab_runtime import MatlabError
    return isinstance(exc, MatlabError)


def _matlab_message(exc: BaseException) -> str:
    from .matlab_runtime import GENERIC_IDENTIFIERS, friendly
    message, identifier = friendly(exc)
    if (_is_matlab_error(exc) or identifier.startswith("MATLAB:")
            or identifier in GENERIC_IDENTIFIERS):
        return message
    return _format_exception(exc)


def _where(label: str | None, line: int) -> str:
    return f"{label} (line {line})" if label else f"line {line}"


def _matlab_frames(exc: BaseException, line_maps: dict[str, list[int]],
                   runtime, lines: list[str]) -> list[tuple]:
    """
    The MATLAB frames of a traceback, outermost first: ``(function or file
    name or None for the script itself, MATLAB line, that line's text)``.
    """
    from .matlab import _PY_RESERVED
    frames = []
    tb = exc.__traceback__
    while tb is not None:
        code = tb.tb_frame.f_code
        filename = code.co_filename
        label = None
        if filename in line_maps:
            mapping, text = line_maps[filename], lines
        elif filename in runtime.frames:
            label, mapping, text = runtime.frames[filename]
        else:
            tb = tb.tb_next
            continue
        if code.co_name != "<module>":
            label = code.co_name
            if label.endswith("_") and label[:-1] in _PY_RESERVED:
                label = label[:-1]
        if 0 < tb.tb_lineno <= len(mapping):
            mline = mapping[tb.tb_lineno - 1]
            source = text[mline - 1].strip() if 0 < mline <= len(text) else ""
            frames.append((label, mline, source))
        tb = tb.tb_next
    return frames


def _is_module(value: Any) -> bool:
    import types
    return isinstance(value, types.ModuleType)
