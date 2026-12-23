"""
Validators.
===========
The ``mustBe…`` functions an ``arguments`` block names (they work on their
own too), and ``namedargs2cell``. The blocks themselves are read by
:mod:`.matlab` and applied by :meth:`.matlab_runtime.Runtime.bind_arguments`.

A mixin of :class:`.matlab_runtime._Library`, imported the way
:mod:`.lib_stats` explains.
"""

from __future__ import annotations

import os

import numpy as np

from . import matlab_runtime as _mr
from .matlab_runtime import (
    Cell,
    MatlabError,
    Struct,
    _as_array,
    _as_text,
    _dims_of,
    _is_function,
    _numel,
)


def _numbers(x) -> np.ndarray:
    """The elements of a numeric (or logical, or char) value."""
    if isinstance(x, (Cell, Struct, dict)) or _is_function(x):
        raise MatlabError("Value must be numeric or logical.")
    if isinstance(x, str):
        return np.array([float(ord(c)) for c in x])
    return np.asarray(_as_array(x)).reshape(-1)


def _check(ok, text: str) -> None:
    if not ok:
        raise MatlabError(text)


def _compare(op, words: str):
    def validator(self, x, limit):
        bound = _numbers(limit)
        _check(bool(np.all(op(_numbers(x), bound[0]))),
               f"Value must be {words} {_mr._num2str(bound[0], None)}.")
    return validator


def _each(test, words: str):
    def validator(self, x):
        _check(bool(np.all(test(_numbers(x)))), f"Value must be {words}.")
    return validator


def _texts(x) -> list | None:
    """The text in a char vector, string array or cell of char, or None."""
    if isinstance(x, str):
        return [x]
    if isinstance(x, Cell) and all(isinstance(v, str) for v in x):
        return list(x)
    return None


class ArgumentLibrary:
    """Validators: see the module's docstring."""

    f_mustBePositive = _each(lambda v: v > 0, "positive")
    f_mustBeNonnegative = _each(lambda v: v >= 0, "nonnegative")
    f_mustBeNegative = _each(lambda v: v < 0, "negative")
    f_mustBeNonpositive = _each(lambda v: v <= 0, "nonpositive")
    f_mustBeNonzero = _each(lambda v: v != 0, "nonzero")
    f_mustBeFinite = _each(np.isfinite, "finite")
    f_mustBeNonNan = _each(lambda v: ~np.isnan(v), "nonNaN")
    f_mustBeReal = _each(lambda v: np.isreal(v), "real")
    f_mustBeInteger = _each(
        lambda v: np.isreal(v) & np.isfinite(v) & (np.floor(v.real)
                                                   == v.real), "integer")
    f_mustBeGreaterThan = _compare(np.greater, "greater than")
    f_mustBeGreaterThanOrEqual = _compare(np.greater_equal,
                                          "greater than or equal to")
    f_mustBeLessThan = _compare(np.less, "less than")
    f_mustBeLessThanOrEqual = _compare(np.less_equal,
                                       "less than or equal to")

    def f_mustBeNumeric(self, x):
        _check(self.f_isnumeric(x), "Value must be numeric.")

    def f_mustBeNumericOrLogical(self, x):
        _check(self.f_isnumeric(x) or self.f_islogical(x),
               "Value must be numeric or logical.")

    def f_mustBeFloat(self, x):
        _check(self.f_class(x) in ("double", "single"),
               "Value must be floating point.")

    def f_mustBeNonempty(self, x):
        n = 1 if isinstance(x, _mr.Str) else len(x) if isinstance(x, str) \
            else _numel(x)
        _check(n > 0, "Value must not be empty.")

    def f_mustBeScalarOrEmpty(self, x):
        _check((len(x) if isinstance(x, str) and not isinstance(x, _mr.Str)
                else _numel(x)) <= 1, "Value must be a scalar or empty.")

    def f_mustBeVector(self, x, *_):
        dims = _dims_of(x) if not isinstance(x, str) else (1, len(x))
        _check(len(dims) == 2 and 1 in dims, "Value must be a vector.")

    def f_mustBeText(self, x):
        _check(_texts(x) is not None, "Value must be a character vector, "
               "string array, or cell array of character vectors.")

    def f_mustBeTextScalar(self, x):
        _check(isinstance(x, str),
               "Value must be a character vector or string scalar.")

    def f_mustBeNonzeroLengthText(self, x):
        texts = _texts(x)
        _check(texts is not None and all(texts), "Value must be text with "
               "one or more characters.")

    def f_mustBeA(self, x, classes):
        names = _texts(classes) or []
        _check(any(self.f_isa(x, n) for n in names),
               f"Value must be one of the following types: "
               f"{', '.join(repr(n) for n in names)}.")

    def f_mustBeMember(self, x, allowed):
        texts = _texts(allowed)
        if texts is not None:
            given = _texts(x)
            _check(given is not None and all(g in texts for g in given),
                   "Value must be a member of this set: "
                   + ", ".join(f'"{t}"' for t in texts))
            return
        values = _numbers(allowed)
        _check(bool(np.all(np.isin(_numbers(x), values))),
               "Value must be a member of this set: "
               + ", ".join(_mr._num2str(v, None) for v in values))

    def f_mustBeInRange(self, x, lower, upper, *flags):
        words = {_as_text(f).lower() for f in flags}
        v = _numbers(x)
        lo, hi = _numbers(lower)[0], _numbers(upper)[0]
        open_low = words & {"exclusive", "exclude-lower"}
        open_high = words & {"exclusive", "exclude-upper"}
        ok = (v > lo if open_low else v >= lo) & (
            v < hi if open_high else v <= hi)
        low = "greater than" + ("" if open_low else " or equal to")
        high = "less than" + ("" if open_high else " or equal to")
        _check(bool(np.all(ok)),
               f"Value must be {low} {_mr._num2str(lo, None)}, and {high} "
               f"{_mr._num2str(hi, None)}.")

    def f_mustBeFile(self, name):
        _check(isinstance(name, str) and os.path.isfile(
            self.rt.resolve(name)), "The following files do not exist: "
            f"'{_as_text(name) if isinstance(name, str) else name}'.")

    def f_mustBeFolder(self, name):
        _check(isinstance(name, str) and os.path.isdir(
            self.rt.resolve(name)), "The following folders do not exist: "
            f"'{_as_text(name) if isinstance(name, str) else name}'.")

    def f_namedargs2cell(self, s):
        """``namedargs2cell(s)``: a struct as ``{'name', value, …}``."""
        if not isinstance(s, Struct):
            raise MatlabError("namedargs2cell: the input must be a scalar "
                              "struct.")
        out = []
        for name, value in s.items():
            out += [name, value]
        return Cell(out)


