"""
Running cells against the console's interpreter — the shared workspace.

Each code cell runs as a MATLAB script of its own. Its printed output and
its figures are captured onto the cell instead of going to the console's
transcript and figure area: a live script's output belongs under its code.

While a cell runs, the **current folder** is the live script's own folder,
so ``audioread('musique.wav')`` and a function file saved beside the script
resolve the way they do in MATLAB. The folder is restored afterwards.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from ..figures import FigureSpec, set_figure_sink
from ..matlab import MatlabSyntaxError, translate
from .document import Cell, CellOutput, LiveDocument


@contextmanager
def current_folder(folder: str | Path | None) -> Iterator[None]:
    """Run with ``folder`` as the working directory, then go back."""
    if folder is None or not Path(folder).is_dir():
        yield
        return
    before = os.getcwd()
    os.chdir(folder)
    try:
        yield
    finally:
        os.chdir(before)


class LiveRunner:
    """Runs a document's code cells, one at a time or in sequence."""

    def __init__(self, interpreter) -> None:
        self.interpreter = interpreter
        #: Called after each cell runs — the editor redraws that cell's output.
        self.on_cell_done: Callable[[Cell], None] | None = None

    def run_cell(self, cell: Cell, folder: str | Path | None = None,
                 document: LiveDocument | None = None) -> CellOutput:
        """Run one code cell and store what it produced on it."""
        if not cell.is_code:
            return CellOutput()
        figures: list[FigureSpec] = []
        interpreter = self.interpreter
        previous_sink = set_figure_sink(figures.append)
        # `close all` in a cell closes the figures this cell has drawn.
        previous_close = interpreter.close_figures
        interpreter.close_figures = figures.clear
        try:
            with current_folder(folder):
                results = interpreter.run_script(
                    cell.source if document is None
                    else with_local_functions(document, cell), "matlab",
                    folder=str(folder) if folder else None)
        finally:
            set_figure_sink(previous_sink)
            interpreter.close_figures = previous_close
        text = "\n".join(t for t in (r.display() if not r.error else
                                     _without_error(r) for r in results) if t)
        errors = [r for r in results if r.error]
        error = ""
        if errors:
            error = "\n".join(p for p in (errors[-1].error, errors[-1].hint) if p)
        cell.output = CellOutput(text=text, error=error, figures=figures)
        if self.on_cell_done is not None:
            self.on_cell_done(cell)
        return cell.output

    def run_cells(self, document: LiveDocument, cells: list[Cell],
                  *, stop_on_error: bool = True) -> bool:
        """Run the given cells in document order; False if one failed."""
        for cell in cells:
            if not cell.is_code:
                continue
            output = self.run_cell(cell, document.folder, document)
            if stop_on_error and not output.ok:
                return False
        return True

    def run_all(self, document: LiveDocument) -> bool:
        return self.run_cells(document, document.cells)

    def run_to(self, document: LiveDocument, cell: Cell) -> bool:
        """Every code cell from the top down to and including ``cell``."""
        index = document.index(cell)
        return self.run_cells(document, document.cells[:index + 1])


_FUNCTION = re.compile(r"^[ \t]*function\b", re.MULTILINE)
_BLOCK_COMMENT = re.compile(r"^[ \t]*%\{[ \t]*$.*?^[ \t]*%\}[ \t]*$",
                            re.MULTILINE | re.DOTALL)


def with_local_functions(document: LiveDocument, cell: Cell) -> str:
    """
    ``cell``'s code followed by the document's local functions, which in a
    MATLAB script may be in any section after the code and serve all of them.
    Its own line numbers do not change.

    Code may also follow a function, in the same section or a later one, as
    MATLAB allows from R2024a.
    """
    parts = [(other, _split_functions(other.source))
             for other in document.code_cells()]
    if all(split is not None for _other, split in parts):
        own = next((split[0] for other, split in parts if other is cell),
                   cell.source)
        functions = [split[1] for _other, split in parts if split[1]]
        if not functions or not own.strip():
            return own
        return "\n".join([own, *functions])

    # A function that runs over a section break: everything from the first
    # ``function`` on is function text.
    own, functions, started = cell.source, [], False
    for other in document.code_cells():
        code = other.source
        if not started:
            # Blank block comments out, keeping every offset where it was.
            found = _FUNCTION.search(_BLOCK_COMMENT.sub(
                lambda m: re.sub(r"[^\n]", " ", m.group()), code))
            if found is None:
                continue
            started, code = True, code[found.start():]
            if other is cell:
                own = cell.source[:found.start()]
        elif other is cell:
            own = ""
        functions.append(code)
    if not functions or not own.strip():
        return own
    return "\n".join([own, *functions])


def _split_functions(code: str) -> tuple[str, str] | None:
    """``code`` as ``(the rest, its functions)``, the rest keeping its line
    numbers; None when the functions cannot be read on their own."""
    if not _FUNCTION.search(_BLOCK_COMMENT.sub("", code)):
        return code, ""
    try:
        chunks = sorted(translate(code), key=lambda c: c.first)
    except MatlabSyntaxError:
        return None
    lines = code.split("\n")
    rest, functions = list(lines), []
    for chunk, after in zip(chunks, [*chunks[1:], None], strict=True):
        if not chunk.function:
            continue
        start = chunk.first - 1
        stop = len(lines) if after is None else after.first - 1
        functions += lines[start:stop]
        rest[start:stop] = [""] * (stop - start)
    return "\n".join(rest), "\n".join(functions)


def _without_error(result) -> str:
    """A failed statement's output, without the error (shown separately)."""
    return (result.output or "").rstrip("\n")
