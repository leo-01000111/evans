"""
Categorical arrays.
===================
``c = categorical(["red" "blue" "red"])``: values out of a fixed list of
names. Kept as the number of each value's category, 0 for ``<undefined>``,
beside the list itself (:class:`Categorical`); indexing, joining and
display come from the class datetimes use.
"""

from __future__ import annotations

import numpy as np

from . import matlab_runtime as _mr
from .lib_dates import _Vec
from .matlab_runtime import (
    Cell,
    MatlabError,
    Missing,
    _as2d,
    _as_text,
    _normalise,
    _scalar_of,
)

UNDEFINED = "<undefined>"


def _bools(a: np.ndarray):
    return bool(a.flat[0]) if a.size == 1 else _normalise(a)


class Categorical(_Vec):
    """``a`` holds category numbers; ``fmt`` is (names, whether ordered)."""

    ml_class = "categorical"

    @property
    def names(self) -> tuple[str, ...]:
        return self.fmt[0]

    @property
    def ordinal(self) -> bool:
        return self.fmt[1]

    @staticmethod
    def _missing():
        return 0

    def _text(self, v) -> str:
        return self.names[v - 1] if v else UNDEFINED

    def _texts_in(self, a):
        return self.texts()

    def _coerce_value(self, value):
        """Something assigned in: its names must be known ones, or a plain
        (unordered) array gains them."""
        other = value if isinstance(value, Categorical) else make(value)
        return Categorical(self._codes_of(other), self.fmt)

    def _codes_of(self, other: Categorical) -> np.ndarray:
        where = {n: k + 1 for k, n in enumerate(self.names)}
        table = np.array([0, *(where.get(n, 0) for n in other.names)])
        lost = [n for n in other.names if n not in where]
        if lost and np.any((table[other.a] == 0) & (other.a > 0)):
            raise MatlabError(
                f"'{lost[0]}' is not a category of this array. Add it with "
                f"addcats first.")
        return table[other.a]

    def _ml_assign(self, rt, kind, key, rest, value, owned=False):
        target = self
        if kind == "()" and not (isinstance(value, np.ndarray)
                                 and value.size == 0) and not self.ordinal:
            other = value if isinstance(value, Categorical) else make(value)
            used = [n for k, n in enumerate(other.names)
                    if np.any(other.a == k + 1)]
            new = [n for n in used if n not in self.names]
            if new:
                target = Categorical(self.a, ((*self.names, *new), False))
        return _Vec._ml_assign(target, rt, kind, key, rest, value, owned)

    # comparing ----------------------------------------------------

    def _pair(self, other) -> tuple[np.ndarray, np.ndarray]:
        """Both sides as numbers of one list of names."""
        if not isinstance(other, Categorical):
            if not isinstance(other, (str, Cell)):
                raise MatlabError("A categorical array compares with "
                                  "another, or with text.")
            other = make(other)
        elif self.ordinal != other.ordinal or (
                self.ordinal and self.names != other.names):
            raise MatlabError("Ordinal categorical arrays must have the "
                              "same categories to be compared.")
        where = {n: k + 1 for k, n in enumerate(self.names)}
        table = np.array([0, *(where.get(n, -1) for n in other.names)])
        return self.a, table[other.a]

    def __eq__(self, other):
        a, b = self._pair(other)
        return _bools((a == b) & (a != 0))

    def __ne__(self, other):
        a, b = self._pair(other)
        return _bools((a != b) | (a == 0))

    def _order(self, other, op):
        if not self.ordinal:
            raise MatlabError("Relational comparison is not allowed for "
                              "categorical arrays that are not ordinal.")
        a, b = self._pair(other)
        if np.any(b == -1):
            raise MatlabError("The value compared with must be one of the "
                              "categories.")
        return _bools(op(a, b) & (a != 0) & (b != 0))

    def __lt__(self, o): return self._order(o, np.less)
    def __le__(self, o): return self._order(o, np.less_equal)
    def __gt__(self, o): return self._order(o, np.greater)
    def __ge__(self, o): return self._order(o, np.greater_equal)

    __hash__ = None

    # the older builtins, through ``install_dispatch`` ---------------

    def ml_isequal(self, lib, *others):
        return all(isinstance(o, Categorical) and o.a.shape == self.a.shape
                   and self.texts() == o.texts() for o in others)

    def ml_sort(self, lib, *args, nargout=1):
        down = any(str(a).lower() == "descend" for a in args)
        flat = self.flat()
        # Undefined values come last, whichever the direction.
        keys = np.where(flat == 0, len(self.names) + 1,
                        -flat if down else flat)
        order = np.argsort(keys, kind="stable")
        shape = self.a.shape
        out = self._new(flat[order].reshape(shape, order="F"))
        return out if nargout <= 1 else (out, _normalise(
            (order + 1.0).reshape(shape, order="F")))

    def ml_unique(self, lib, *_args, nargout=1):
        flat = self.flat()
        codes, first, back = np.unique(flat, return_index=True,
                                       return_inverse=True)
        out = self._new(codes.reshape((1, -1) if self.a.shape[0] == 1
                                      and self.a.shape[1] > 1 else (-1, 1)))
        return out if nargout <= 1 else (
            out, (first + 1.0).reshape(-1, 1),
            (back.reshape(-1) + 1.0).reshape(-1, 1))[:nargout]


def make(values, valueset=None, names=None, ordinal=False) -> Categorical:
    """The categorical array of text, numbers or logicals."""
    if isinstance(values, Categorical):
        texts, shape = values.texts(), values.a.shape
        found = [n for n in values.names]
        if valueset is None and names is None:
            return Categorical(values.a, (values.names,
                                          ordinal or values.ordinal))
    elif isinstance(values, (str, Cell)):
        items = [values] if isinstance(values, str) else list(values)
        texts = ["" if isinstance(v, Missing) else str(v).strip()
                 for v in items]
        shape = (1, 1) if isinstance(values, str) else values.dims
        found = sorted({t for t in texts if t not in ("", UNDEFINED)})
    else:
        a = _as2d(np.asarray(values))
        flat = a.reshape(-1, order="F")
        shape = a.shape

        def name(v) -> str:
            if flat.dtype.kind == "b":
                return "true" if v else "false"
            return "" if v != v else _mr._num2str(float(v), None)
        texts = [name(v) for v in flat]
        found = [name(v) for v in np.unique(flat[flat == flat])]
    if valueset is not None:
        if isinstance(valueset, Categorical):
            order = valueset.texts()
        elif isinstance(valueset, (str, Cell)):
            order = [str(v) for v in ([valueset] if isinstance(valueset, str)
                                      else valueset)]
        else:
            order = [make(float(v) if np.asarray(valueset).dtype.kind != "b"
                          else bool(v)).names[0]
                     for v in np.asarray(valueset).reshape(-1)]
    else:
        order = found
    if len(set(order)) != len(order):
        raise MatlabError("VALUESET must not contain duplicates.")
    shown = order if names is None else [
        str(v) for v in ([names] if isinstance(names, str) else names)]
    if len(shown) != len(order):
        raise MatlabError("The number of category names must match the "
                          "number of values.")
    # Several values may share a name: they become one category.
    unique = list(dict.fromkeys(shown))
    where = {v: unique.index(n) + 1 for v, n in zip(order, shown,
                                                    strict=True)}
    codes = np.array([where.get(t, 0) for t in texts], int)
    return Categorical(codes.reshape(shape, order="F"),
                       (tuple(unique), ordinal))


def join(rows: list[list]) -> Categorical:
    """``[a b; c]`` with a categorical array in it."""
    parts = [[x if isinstance(x, Categorical) else make(x) for x in row
              if not (isinstance(x, np.ndarray) and x.size == 0)]
             for row in rows]
    parts = [r for r in parts if r]
    every = [x for r in parts for x in r]
    if any(x.ordinal for x in every) and len(
            {x.names for x in every if x.ordinal}) > 1:
        raise MatlabError("Ordinal categorical arrays must have the same "
                          "categories to be joined.")
    names = tuple(dict.fromkeys(n for x in every for n in x.names))
    base = Categorical(np.zeros((0, 0), int),
                       (names, any(x.ordinal for x in every)))
    try:
        return base._new(np.vstack([np.hstack([base._codes_of(x) for x in r])
                                    for r in parts]))
    except ValueError:
        raise MatlabError("Dimensions of arrays being concatenated are not "
                          "consistent.") from None


def _need(x, who: str) -> Categorical:
    if not isinstance(x, Categorical):
        raise MatlabError(f"{who} needs a categorical array.")
    return x


def _names(x) -> list[str]:
    return [str(x)] if isinstance(x, str) else [str(v) for v in x]


class CategoricalLibrary:
    """The functions on categorical arrays."""

    def f_categorical(self, values=None, *args):
        """``categorical(A, valueset, names, 'Ordinal', true)``."""
        args, ordinal = list(args), False
        while len(args) >= 2 and isinstance(args[-2], str) and args[
                -2].lower() in ("ordinal", "protected"):
            if args[-2].lower() == "ordinal":
                ordinal = bool(_scalar_of(args[-1]))
            args = args[:-2]
        if values is None:
            values = np.zeros((0, 0))
        return make(values, *args, ordinal=ordinal)

    def f_iscategorical(self, x):
        return isinstance(x, Categorical)

    def f_isordinal(self, x):
        return _need(x, "isordinal").ordinal

    def f_isundefined(self, x):
        return _bools(_need(x, "isundefined").a == 0)

    def f_categories(self, x):
        names = _need(x, "categories").names
        return Cell(list(names), rows=len(names))

    def f_iscategory(self, x, names):
        known = _need(x, "iscategory").names
        return _bools(np.array([[n in known for n in _names(names)]]))

    def f_countcats(self, x, dim=None):
        c = _need(x, "countcats")
        axis = int(_scalar_of(dim)) - 1 if dim is not None else (
            1 if c.a.shape[0] == 1 else 0)
        out = np.stack([np.count_nonzero(c.a == k + 1, axis=axis)
                        for k in range(len(c.names))], axis=axis)
        return _normalise(out.astype(float))

    def f_addcats(self, x, names):
        c = _need(x, "addcats")
        return Categorical(c.a, (tuple(dict.fromkeys(
            (*c.names, *_names(names)))), c.ordinal))

    def f_removecats(self, x, names=None):
        """``removecats(c, names)``; without names, the unused ones go."""
        c = _need(x, "removecats")
        gone = set(_names(names)) if names is not None else {
            n for k, n in enumerate(c.names) if not np.any(c.a == k + 1)}
        return self._relisted(c, [n for n in c.names if n not in gone])

    def f_setcats(self, x, names):
        return self._relisted(_need(x, "setcats"), _names(names))

    def f_reordercats(self, x, names=None):
        c = _need(x, "reordercats")
        if names is None:
            order = sorted(c.names)
        elif isinstance(names, (str, Cell)):
            order = _names(names)
        else:
            order = [c.names[int(k) - 1]
                     for k in np.asarray(names, float).reshape(-1)]
        if sorted(order) != sorted(c.names):
            raise MatlabError("The new order must hold each of the "
                              "categories once.")
        return self._relisted(c, order)

    def f_renamecats(self, x, old, new=None):
        c = _need(x, "renamecats")
        if new is None:
            old, new = c.names, old
        old, new = list(_names(old)), _names(new)
        if len(old) != len(new):
            raise MatlabError("Give as many new names as old ones.")
        table = dict(zip(old, new, strict=True))
        return Categorical(c.a, (tuple(table.get(n, n) for n in c.names),
                                 c.ordinal))

    def f_mergecats(self, x, old, new=None):
        c = _need(x, "mergecats")
        old = _names(old)
        name = _as_text(new) if new is not None else old[0]
        names = tuple(dict.fromkeys(name if n in old else n
                                    for n in c.names))
        table = np.array([0, *(names.index(name if n in old else n) + 1
                               for n in c.names)])
        return Categorical(table[c.a], (names, c.ordinal))

    @staticmethod
    def _relisted(c: Categorical, order: list[str]) -> Categorical:
        where = {n: k + 1 for k, n in enumerate(order)}
        table = np.array([0, *(where.get(n, 0) for n in c.names)])
        return Categorical(table[c.a], (tuple(order), c.ordinal))


def axis_places(x):
    """
    For a plot along a categorical axis: where each value goes, and the tick
    places and names. None when ``x`` is not categorical.
    """
    if not isinstance(x, Categorical):
        return None
    n = len(x.names)
    return x.flat().astype(float), np.arange(1.0, n + 1), list(x.names)
