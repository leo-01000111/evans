"""
Char arrays of more than one row in library functions
=====================================================
``['ab'; 'cd']`` is a :class:`~.matlab_runtime.CharMatrix`. A function that
only moves elements about works on the character codes; the wrappers here hand
it those and make its answer char again.
"""

from __future__ import annotations

import functools

import numpy as np

from .pages import argument_count

#: These move or pick elements of their first argument. Those marked True know
#: a one-row char already and are wrapped for a matrix alone.
MOVES = {
    "reshape": False, "permute": False, "circshift": False, "rot90": False,
    "squeeze": False, "sortrows": False, "diag": False,
    "triu": False, "tril": False, "flip": True, "unique": True,
}
#: One answer for each character.
TESTS = ("isspace", "isletter", "isstrprop")


def to_chars(a):
    """Character codes as char: a ``str`` for one row, else a matrix."""
    from .matlab_runtime import CharMatrix, MatlabError
    a = np.asarray(a)
    if a.ndim > 2:
        raise MatlabError("Evans has char arrays of two dimensions only.")
    if a.size and (not np.all(np.isfinite(a)) or np.any(a < 0)):
        raise MatlabError("Invalid character code in an assignment into a "
                          "char array.")
    if not a.size:
        return ""
    rows = a.reshape(1, -1) if a.ndim < 2 else a
    text = ["".join(chr(int(c)) for c in row) for row in rows]
    return text[0] if len(text) == 1 else CharMatrix(text)


def to_codes(x):
    """The codes of a char value; anything else as it is."""
    from .matlab_runtime import CharMatrix
    if isinstance(x, CharMatrix):
        return x.codes()
    if type(x) is str:
        return np.array([float(ord(c)) for c in x]) if x else np.zeros((0, 0))
    return x


def _moves(method, matrix_only: bool):
    counted = argument_count(method)

    @functools.wraps(method)
    def run(self, *args, **kwargs):
        from .matlab_runtime import CharMatrix
        counted(args)
        x = args[0] if args else None
        if not isinstance(x, CharMatrix) and (matrix_only or type(x) is not str):
            return method(self, *args, **kwargs)
        out = method(self, to_codes(x), *args[1:], **kwargs)
        if isinstance(out, tuple):
            return (to_chars(out[0]), *out[1:])
        return to_chars(out)
    return run


def _rows(method):
    """``ismember(a, b, 'rows')``: whole rows of text."""
    counted = argument_count(method)

    @functools.wraps(method)
    def run(self, *args, **kwargs):
        from .matlab_runtime import CharMatrix
        counted(args)
        if any(isinstance(a, CharMatrix) for a in args[:2]) and any(
                isinstance(a, str) and a.lower() == "rows" for a in args[2:]):
            args = (*map(to_codes, args[:2]), *args[2:])
        return method(self, *args, **kwargs)
    return run


def _tests(method):
    counted = argument_count(method)

    @functools.wraps(method)
    def run(self, *args, **kwargs):
        from .matlab_runtime import CharMatrix
        counted(args)
        if not args or not isinstance(args[0], CharMatrix):
            return method(self, *args, **kwargs)
        return np.array([np.atleast_1d(method(self, row, *args[1:], **kwargs))
                         for row in args[0].rows], bool)
    return run


def install(library) -> None:
    """Wrap the functions of ``library`` listed here."""
    def wrap(name, make, *more):
        setattr(library, f"f_{name}", make(getattr(library, f"f_{name}"), *more))
    for name, matrix_only in MOVES.items():
        wrap(name, _moves, matrix_only)
    wrap("ismember", _rows)
    for name in TESTS:
        wrap(name, _tests)
