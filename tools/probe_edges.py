"""
Call every console function with awkward inputs and report raw Python errors.

    python tools/probe_edges.py [names ...] [--report FILE] [--slow 2]

A MATLAB user should never see a Python exception: every failure is either
MATLAB's own error (``MatlabError``) or one of the Python errors that
:func:`evans.console.matlab_runtime.friendly` translates into MATLAB's words
("Not enough input arguments." and the like). This script calls each library
function with a fixed set of edge-case inputs (no arguments, too many, empty,
text, cells, complex, NaN, integer and single classes, odd ``dim`` values)
and lists every call where some other Python exception escaped, grouped by
function and exception, with the MATLAB line that reproduces it.

A call that fails with the generic "invalid input type" error
(``Evans:invalidInputType`` / ``Evans:invalidInputValue``, which
``friendly`` gives a conversion error inside a library function) is not
counted as raw, but it is listed in its own "generic" section: MATLAB
accepts some of those inputs (text as its character codes, say), so each
one still wants a look.

It finds crashes, not wrong answers: a call that returns any value passes.
It runs in a temporary folder, skips functions with side effects outside
the process (files, the system, dialogs, sound, waiting), and reports calls
slower than ``--slow`` seconds. It costs no tokens; run it before a release
or once a week, and put what it finds in the roadmap.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import math
import os
import sys
import tempfile
import time
import warnings
from collections import defaultdict
from pathlib import Path

os.environ.setdefault("PYQTGRAPH_QT_LIB", "PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np  # noqa: E402

from evans.console import Interpreter, set_figure_sink  # noqa: E402
from evans.console.figures import recording_sink  # noqa: E402
from evans.console.matlab_runtime import (  # noqa: E402
    GENERIC_IDENTIFIERS,
    Cell,
    MatlabError,
    Str,
    Struct,
    friendly,
)

#: Functions with effects beyond the process, or that wait: never called.
SKIP = frozenset("""
delete rmdir mkdir movefile copyfile save savefig saveas print exportgraphics
writematrix writetable writecell writestruct writelines csvwrite dlmwrite
xlswrite audiowrite imwrite fopen fclose fwrite fprintf fputs diary cd addpath
rmpath savepath system dos unix exit quit pause input keyboard
waitforbuttonpress ginput uiwait uiresume msgbox errordlg warndlg helpdlg
questdlg inputdlg listdlg uigetfile uiputfile uigetdir sound soundsc play
beep web open edit winopen publish clc clear clearvars close openfig
open_system save_system close_system new_system sim load_system run
zip unzip tar untar gzip gunzip mex loadlibrary setenv rng tic
""".split())

ROW = np.array([1.0, 2.0, 3.0])
COL = np.array([[1.0], [2.0], [3.0]])
MAT = np.array([[1.0, 2.0], [3.0, 4.0]])

#: (MATLAB text, value) for one argument.
VALUES = [
    ("3", 3.0), ("0", 0.0), ("-1.5", -1.5), ("NaN", math.nan),
    ("2+1i", 2 + 1j), ("int8(5)", np.int8(5)), ("single(2)", np.float32(2)),
    ("true", True), ("[1 2 3]", ROW), ("[1;2;3]", COL), ("[1 2;3 4]", MAT),
    ("[]", np.zeros((0, 0))), ("zeros(0,3)", np.zeros((0, 3))),
    ("'abc'", "abc"), ("''", ""), ('"abc"', Str("abc")),
    ("{1,'a'}", Cell([1.0, "a"])), ("struct('a',1)", Struct(a=1.0)),
]

#: Argument lists beyond one argument.
COMBOS = [
    ("[1 2;3 4], 2", (MAT, 2.0)), ("[1 2;3 4], 1.5", (MAT, 1.5)),
    ("[1 2;3 4], 'all'", (MAT, "all")), ("[1 2;3 4], 0", (MAT, 0.0)),
    ("[1 2 3], [1 2 3]", (ROW, ROW)), ("[1 2 3], [1 2]", (ROW, ROW[:2])),
    ("3, 'abc'", (3.0, "abc")), ("'abc', 3", ("abc", 3.0)),
    ("1, 1, 1, 1, 1, 1, 1, 1", (1.0,) * 8),
]


def cases():
    yield "", ()
    for text, value in VALUES:
        yield text, (value,)
    yield from COMBOS


def is_raw(exc: BaseException) -> bool:
    """A Python error the user would see as such, not in MATLAB's words."""
    if isinstance(exc, MatlabError):
        return False
    _, identifier = friendly(exc)
    return identifier == type(exc).__name__


def is_generic(exc: BaseException) -> bool:
    """A conversion error that reaches the user as the generic message."""
    return (not isinstance(exc, MatlabError)
            and friendly(exc)[1] in GENERIC_IDENTIFIERS)


def probe(names: list[str] | None, slow: float):
    previous = set_figure_sink(recording_sink())
    it = Interpreter()
    rt = it._matlab_runtime()
    chosen = sorted(names or rt.lib.names)
    found: dict[tuple, list[str]] = defaultdict(list)
    generic: dict[tuple, list[str]] = defaultdict(list)
    slow_calls: list[tuple[float, str]] = []
    calls = 0
    for name in chosen:
        if name in SKIP:
            continue
        for text, args in cases():
            line = f"{name}({text})"
            try:
                fn = rt.lookup(name, rt.ns, rt.ns, dispatch=False)
            except Exception:  # noqa: BLE001
                break
            start = time.perf_counter()
            calls += 1
            try:
                with contextlib.redirect_stdout(io.StringIO()), \
                        contextlib.redirect_stderr(io.StringIO()), \
                        warnings.catch_warnings(), \
                        np.errstate(all="ignore"):
                    warnings.simplefilter("ignore")
                    rt.call(fn, args, nargout=1)
            except (KeyboardInterrupt, SystemExit):
                raise
            except BaseException as exc:          # noqa: BLE001
                if is_raw(exc):
                    first = (str(exc).splitlines() or [""])[0][:120]
                    found[(name, type(exc).__name__, first)].append(line)
                elif is_generic(exc):
                    first = (str(exc).splitlines() or [""])[0][:120]
                    generic[(name, type(exc).__name__, first)].append(line)
            took = time.perf_counter() - start
            if took > slow:
                slow_calls.append((took, line))
    set_figure_sink(previous)
    return chosen, calls, found, generic, slow_calls


def _by_name(found) -> dict[str, list]:
    by_name: dict[str, list] = defaultdict(list)
    for (name, kind, message), lines in found.items():
        by_name[name].append((kind, message, lines))
    return by_name


def _entries(by_name, heading: str) -> list[str]:
    out = []
    for name in sorted(by_name):
        out.append(f"{heading} {name}")
        for kind, message, lines in sorted(by_name[name]):
            shown = ", ".join(f"`{s}`" for s in lines[:4])
            more = f" and {len(lines) - 4} more" if len(lines) > 4 else ""
            out.append(f"- {kind}: {message} ({shown}{more})")
        out.append("")
    return out


def report(chosen, calls, found, generic, slow_calls) -> str:
    by_name, by_generic = _by_name(found), _by_name(generic)
    out = [f"# Edge probe: {len(by_name)} functions leak Python errors",
           "",
           f"{len(chosen)} functions, {calls} calls, "
           f"{sum(len(v) for v in found.values())} raw errors "
           f"({len(found)} distinct); "
           f"{sum(len(v) for v in generic.values())} generic "
           f"({len(generic)} distinct, in {len(by_generic)} functions).",
           ""]
    out += _entries(by_name, "##")
    if by_generic:
        out += ["## Generic: invalid input type", "",
                "Conversion errors shown as the generic message. MATLAB "
                "accepts some of these inputs: check each.", ""]
        out += _entries(by_generic, "###")
    if slow_calls:
        out.append("## Slow calls")
        for took, line in sorted(slow_calls, reverse=True):
            out.append(f"- {took:.1f} s: `{line}`")
        out.append("")
    return "\n".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("names", nargs="*", help="only these functions")
    parser.add_argument("--report", help="write the report to this file")
    parser.add_argument("--slow", type=float, default=2.0,
                        help="report calls slower than this (seconds)")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        here = os.getcwd()
        os.chdir(folder)
        try:
            result = probe(args.names or None, args.slow)
        finally:
            os.chdir(here)
    text = report(*result)
    if args.report:
        Path(args.report).write_text(text, encoding="utf-8")
    print(text if not args.report else text.splitlines()[2])
    return 1 if result[2] else 0


if __name__ == "__main__":
    raise SystemExit(main())
