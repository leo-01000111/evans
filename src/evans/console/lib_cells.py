"""
Cells and structs.
==================
Mapping over arrays and cells, and converting between cells, structs and matrices.

A mixin of :class:`.matlab_runtime._Library`: each ``f_<name>`` method is
the MATLAB function ``<name>``. It is imported by :mod:`.matlab_runtime`
just before ``_Library`` is defined, so the helpers above that line can be
imported from it by name; anything defined further down is reached through
the module (``_mr._sprintf``) at call time. Import :mod:`.matlab_runtime` first, never this module on
its own: the two import each other.
"""

from __future__ import annotations

import copy
import math
from collections.abc import Mapping

import numpy as np

from . import matlab_runtime as _mr  # noqa: F401
from . import numtypes as nt
from .chars import to_chars
from .matlab_runtime import (
    Cell,
    MatlabError,
    StrArray,
    Struct,
    StructArray,
    _as2d,
    _as_array,
    _dims_of,
    _is_function,
    _is_lti,
    _is_number,
    _is_sym,
    _nargout,
    _nd,
    _normalise,
    _numel,
    _restring_like,
    _scalar,
    _shape,
)

# cellfun's old string forms, named by MATLAB for speed: cellfun('isempty', c).
_LEGACY = ("isempty", "islogical", "isreal", "length", "ndims", "prodofsize",
           "size", "isclass")


def _option_name(a) -> str:
    """``cellfun``'s option that ``a`` names, in full or by two letters or
    more of its start; '' if none."""
    given = str(a).lower() if isinstance(a, str) else ""
    return next((full for full in ("uniformoutput", "errorhandler")
                 if len(given) > 1 and full.startswith(given)), "")


def _is_cellstr(x) -> bool:
    return isinstance(x, Cell) and all(isinstance(v, str) for v in x)


def _names(x, fn: str) -> list[str]:
    """A field name, or a cell of them, as a list."""
    if isinstance(x, str):
        return [x]
    if _is_cellstr(x):
        return list(x)
    raise MatlabError(f"{fn}: field names must be a character vector or a "
                      f"cell array of character vectors.")


def _elements(x) -> list:
    """``x``'s elements in MATLAB's linear (column-major) order."""
    if isinstance(x, Cell):
        return list(x)
    if isinstance(x, StructArray):
        return list(x)
    if isinstance(x, Struct):
        return [x]
    if isinstance(x, str):
        return list(x)
    a = _as2d(_as_array(x))
    flat = a.reshape(-1, order="F")
    if a.dtype == bool:
        return [bool(v) for v in flat]
    return [_scalar(v) for v in flat]


def _shaped_numbers(values: list, shape: tuple[int, int], dtype):
    a = np.array(values, dtype=dtype).reshape(shape, order="F") \
        if values else np.zeros(shape, dtype=dtype)
    out = _normalise(a)
    return _scalar(out) if not isinstance(out, np.ndarray) else out


def _unfold(out, dims: tuple[int, ...]):
    """An answer laid out as the 2-D view (``2×6``) of an N-D input, given
    that input's full shape (``2×3×2``) again."""
    if isinstance(out, np.ndarray) and out.size == math.prod(dims):
        return _nd(out.reshape(dims, order="F"))
    if isinstance(out, (Cell, StructArray)) and len(out) == math.prod(dims):
        out.nd = tuple(dims)
        out.rows = dims[0]
    return out


def _struct_array(items: list, shape: tuple[int, int]):
    """Structs in the shape of the input: one, or an array of them."""
    if len(items) == 1:
        return items[0]
    return StructArray(items, rows=shape[0])


def _classify(v):
    """(class, value) of a scalar a uniform output may hold, else None."""
    if isinstance(v, (bool, np.bool_)):
        return "logical", bool(v)
    if nt.is_typed(v) and (not isinstance(v, np.ndarray) or v.size == 1):
        # An int8 or single result keeps its class (logical and char do too).
        return nt.num_class(v), np.asarray(v).reshape(-1)[0]
    if _is_number(v):
        return "double", _scalar(v)
    if isinstance(v, _mr.Str):
        return "string", v
    if isinstance(v, _mr.StrArray):
        return ("string", v[0]) if len(v) == 1 else None
    if isinstance(v, str):
        return ("char", v) if len(v) == 1 else None
    if isinstance(v, Struct):
        return "struct", v
    if isinstance(v, StructArray):
        return ("struct", v[0]) if len(v) == 1 else None
    if isinstance(v, np.ndarray) and v.size == 1 and v.dtype != object:
        item = v.reshape(-1)[0]
        if v.dtype == bool:
            return "logical", bool(item)
        if v.dtype.kind in "U":
            return "char", str(item)
        if v.dtype.kind in "biufc":
            return "double", _scalar(item)
    return None


def _equal(a, b, nan_equal: bool) -> bool:
    """MATLAB's isequal of two values."""
    for x, y in ((a, b), (b, a)):
        # A string and a char vector compare by their text.
        if isinstance(x, _mr.Str) and type(y) is str:
            return str(x) == y
        if isinstance(x, _mr.StrArray) and len(x) == 1 and type(y) is str:
            return str(x[0]) == y
    if isinstance(a, StructArray) and len(a) == 1:
        a = a[0]
    if isinstance(b, StructArray) and len(b) == 1:
        b = b[0]
    if isinstance(a, Cell) or isinstance(b, Cell):
        return (isinstance(a, Cell) and isinstance(b, Cell)
                and _dims_of(a) == _dims_of(b)
                and all(_equal(x, y, nan_equal) for x, y in zip(a, b, strict=False)))
    if isinstance(a, StructArray) or isinstance(b, StructArray):
        return (isinstance(a, StructArray) and isinstance(b, StructArray)
                and _shape(a) == _shape(b)
                and all(_equal(x, y, nan_equal) for x, y in zip(a, b, strict=False)))
    if isinstance(a, Mapping) or isinstance(b, Mapping):
        # Field order does not matter, only the names and the values.
        return (isinstance(a, Mapping) and isinstance(b, Mapping)
                and set(a) == set(b)
                and all(_equal(a[k], b[k], nan_equal) for k in a))
    if _is_function(a) or _is_function(b):
        # (``@sin`` is looked up afresh each time: a bound method)
        return a is b or (_is_function(a) and _is_function(b) and a == b)
    if _is_lti(a) or _is_lti(b):
        return _is_lti(a) and _is_lti(b) and _mr.lti_equal(a, b)
    if _is_sym(a) or _is_sym(b):
        if _shape(a) != _shape(b):
            return False
        try:
            return bool(np.all(np.asarray(a == b)))
        except TypeError:
            return False
    if a is None or b is None:
        return _numel(a) == 0 and _numel(b) == 0 and _shape(a) == _shape(b)
    x, y = _codes(a), _codes(b)
    if x is None or y is None:
        raise MatlabError(f"isequal cannot compare a "
                          f"{type(a if x is None else b).__name__} in Evans.")
    if _dims_of(a) != _dims_of(b):
        return False
    if object in (x.dtype, y.dtype):
        return x.shape == y.shape and bool(np.all(x.astype(object) == y.astype(object)))
    return bool(np.array_equal(x, y, equal_nan=nan_equal))


def _codes(x):
    """A numeric, logical or char value as a 2-D numeric array, else None."""
    if isinstance(x, str):
        return np.array([[ord(ch) for ch in x]], dtype=float) if x \
            else np.zeros((0, 0))
    if isinstance(x, _mr.CharMatrix):
        return x.codes()
    if not (_is_number(x) or isinstance(x, (np.ndarray, list))):
        return None
    a = _as2d(_as_array(x))
    if a.dtype == object:
        return None
    if a.dtype.kind in "U":
        a = np.vectorize(ord)(a) if a.size else np.zeros(a.shape)
    if _mr._nt.wide(a):
        return a.astype(object)              # exact: a double drops the last digits
    return a.astype(complex) if np.iscomplexobj(a) else a.astype(float)


# ──────────────────────────────────────────────────────────────
#  union, intersect, setdiff
# ──────────────────────────────────────────────────────────────

def _set_items(x, fname: str) -> list:
    if isinstance(x, str):
        return [x]
    if isinstance(x, Cell) and all(isinstance(v, str) for v in x):
        return list(x)
    raise MatlabError(f"{fname}: a cell array input must be a cell array of "
                      f"character vectors, and the other input text too.")


def _set_class(a, b):
    """The class of a set function's numeric result: 'char', or a dtype."""
    if all(isinstance(x, (str, _mr.CharMatrix)) for x in (a, b)):
        return "char"
    for x in (a, b):
        cls = nt.num_class(x)
        if cls in nt.INTS:
            return nt.INTS[cls]
    if any(nt.num_class(x) == "single" for x in (a, b)):
        return np.dtype(np.float32)
    if all(isinstance(x, (bool, np.bool_)) or (
            isinstance(x, np.ndarray) and x.dtype == bool) for x in (a, b)):
        return np.dtype(bool)
    if any(np.iscomplexobj(x) for x in (a, b)
           if not isinstance(x, (str, _mr.CharMatrix))):
        return np.dtype(complex)
    return np.dtype(float)


def _set_rowish(x) -> bool:
    dims = _dims_of(x)
    return len(dims) == 2 and (dims[0] == 1 or dims == (0, 0))


def _set_operation(fname: str, a, b, options, nargout: int):
    """MATLAB's set functions: ``[C, ia, ib]``. With ``'rows'`` the members
    are the rows of the two matrices, as tuples."""
    order, rows = "sorted", False
    for opt in options:
        o = opt.lower() if isinstance(opt, str) else None
        if o == "rows":
            rows = True
        elif o in ("sorted", "stable"):
            order = o
        else:
            raise MatlabError(f"{fname}: option '{opt}' is not supported in "
                              f"Evans; it takes 'rows', 'sorted' or 'stable'.")
    text = isinstance(a, Cell) or isinstance(b, Cell)
    if text and rows:
        raise MatlabError(f"{fname}: 'rows' is not for cell arrays.")
    if text:
        xs, ys = _set_items(a, fname), _set_items(b, fname)
    else:
        xa, xb = _codes(a), _codes(b)
        if xa is None or xb is None:
            raise MatlabError(f"{fname}: inputs must be numeric, logical, "
                              f"char or cell arrays of character vectors.")
        if rows:
            wide = {x.shape[1] for x in (xa, xb) if x.shape != (0, 0)}
            if len(wide) > 1:
                raise MatlabError("A and B must have the same number of "
                                  "columns.")
            xs = [tuple(r) for r in xa.tolist()]
            ys = [tuple(r) for r in xb.tolist()]
        else:
            xs = xa.reshape(-1, order="F").tolist()
            ys = xb.reshape(-1, order="F").tolist()

    def lost(v) -> bool:
        """NaN, or a row with one: equal to nothing, itself included."""
        return any(e != e for e in v) if rows else v != v

    def firsts(values) -> dict:
        seen: dict = {}
        for k, v in enumerate(values, 1):
            if not lost(v):
                seen.setdefault(v, k)
        return seen

    def nans(values) -> list:
        return [k for k, v in enumerate(values, 1) if lost(v)]

    fa, fb = firsts(xs), firsts(ys)
    # (value, index in A or 0, index in B or 0)
    if fname == "union":
        out = [(v, k, 0) for v, k in fa.items()] \
            + [(xs[k - 1], k, 0) for k in nans(xs)] \
            + [(v, 0, k) for v, k in fb.items() if v not in fa] \
            + [(ys[k - 1], 0, k) for k in nans(ys)]
    elif fname == "intersect":
        out = [(v, k, fb[v]) for v, k in fa.items() if v in fb]
    else:
        out = [(v, k, 0) for v, k in fa.items() if v not in fb] \
            + [(xs[k - 1], k, 0) for k in nans(xs)]
        if fname == "setxor":
            out += [(v, 0, k) for v, k in fb.items() if v not in fa] \
                + [(ys[k - 1], 0, k) for k in nans(ys)]
    if order == "sorted":
        one = _sort_key(text)
        out.sort(key=lambda entry: tuple(map(one, entry[0])) if rows
                 else one(entry[0]))

    row = _set_rowish(a) and (fname == "setdiff" or _set_rowish(b))
    values = [e[0] for e in out]
    if text:
        c = Cell(values, rows=1 if row else len(values))
    else:
        cls = _set_class(a, b)
        arr = np.array(values, dtype=float if cls == "char" else cls)
        c = arr.reshape((len(values), max(xa.shape[1], xb.shape[1]))
                        if rows else (1, -1) if row else (-1, 1))
        if cls == "char":
            c = to_chars(c)
        else:
            c = _normalise(c) if c.size else c

    def where(col: int):
        ks = [float(e[col]) for e in out if e[col]]
        return _normalise(np.array(ks).reshape(-1, 1)) if ks \
            else np.zeros((0, 1))

    if nargout <= 1:
        return c
    if fname == "setdiff":
        return c, where(1)
    return (c, where(1), where(2))[:max(nargout, 1)]


def _sort_key(text: bool):
    def key(v):
        if text:
            return (False, v)
        if isinstance(v, complex):
            return (False, abs(v), np.angle(v))
        return (v != v, v)                          # NaN last
    return key


def _index_column(values) -> np.ndarray:
    return _normalise(np.array(values, dtype=float).reshape(-1, 1)) \
        if len(values) else np.zeros((0, 1))


def unique_values(x, options, nargout: int):
    """
    MATLAB's ``[C, ia, ic] = unique(A, ...)``: sorted (or ``'stable'``)
    distinct values, ``C = A(ia)`` and ``A(:) = C(ic)``. Each NaN is
    distinct. ``C`` is a row for a row input, otherwise a column.
    """
    order, occurrence, rows = "sorted", "first", False
    for opt in options:
        o = opt.lower() if isinstance(opt, str) else None
        if o in ("sorted", "stable"):
            order = o
        elif o in ("first", "last"):
            occurrence = o
        elif o == "rows":
            rows = True
        else:
            raise MatlabError(f"unique: option '{opt}' is not supported in "
                              f"Evans; it takes 'sorted', 'stable', "
                              f"'first', 'last' and 'rows'.")
    text = isinstance(x, Cell)
    if text:
        if not all(isinstance(v, str) for v in x):
            raise MatlabError("Cell array input must be a cell array of "
                              "character vectors.")
        values = list(x)
    else:
        a = _codes(x)
        if a is None:
            raise MatlabError("unique: the input must be numeric, logical, "
                              "char or a cell array of character vectors.")
        if rows and a.ndim == 2:
            values = [tuple(r) for r in a.tolist()]
        else:
            rows = False
            values = a.reshape(-1, order="F").tolist()

    entries: list = []                  # [value, [1-based positions]]
    seen: dict = {}
    for k, v in enumerate(values, 1):
        if v != v:                       # NaN (or a row holding one)
            entries.append([v, [k]])
        elif v in seen:
            seen[v][1].append(k)
        else:
            seen[v] = [v, [k]]
            entries.append(seen[v])
    if order == "sorted":
        if rows:
            entries.sort(key=lambda e: tuple(_sort_key(False)(c)
                                             for c in e[0]))
        else:
            entries.sort(key=lambda e: _sort_key(text)(e[0]))

    dims = _dims_of(x)
    row = len(dims) == 2 and dims[0] == 1
    kept = [e[0] for e in entries]
    if text:
        c = Cell(kept, rows=1 if row else len(kept))
    elif isinstance(x, str):
        c = "".join(chr(int(v)) for v in kept)
    elif rows:
        c = np.array(kept, dtype=a.dtype).reshape(len(kept), a.shape[1])
    elif not values and dims == (0, 0):
        c = np.zeros((0, 0))
    else:
        c = np.array(kept, dtype=a.dtype).reshape((1, -1) if row else (-1, 1))
    if not text and not isinstance(x, str):
        if np.asarray(x).dtype == bool:
            c = c.astype(bool)
        c = _normalise(c) if c.size else c
    if nargout <= 1:
        return c
    pick = 0 if occurrence == "first" else -1
    first = [e[1][pick] for e in entries]
    inverse = [0] * len(values)
    for n, e in enumerate(entries, 1):
        for k in e[1]:
            inverse[k - 1] = n
    return (c, _index_column(first), _index_column(inverse))[:nargout]


class CellLibrary:
    """cellfun, cell2mat, rmfield and the rest."""

    # ── cellfun and arrayfun ────────────────────────────────────

    @_nargout
    def f_cellfun(self, func, *args, nargout=1):
        inputs, uniform = self._map_options("cellfun", args)
        if isinstance(func, str) and func in _LEGACY:
            return self._cellfun_legacy(func, inputs)
        for k, c in enumerate(inputs, 1):
            if not isinstance(c, Cell):
                raise MatlabError(f"cellfun: input #{k + 1} must be a cell "
                                  f"array; use arrayfun for other arrays.")
        return self._map("cellfun", func, inputs, uniform, nargout)

    @_nargout
    def f_arrayfun(self, func, *args, nargout=1):
        inputs, uniform = self._map_options("arrayfun", args)
        for x in inputs:
            if _is_lti(x) or _is_sym(x):
                raise MatlabError("arrayfun over a system or a symbolic "
                                  "array is not supported in Evans.")
        # Each element of a cell reaches the function as a 1×1 cell.
        return self._map("arrayfun", func, inputs, uniform, nargout,
                         wrap_cells=True)

    @staticmethod
    def _map_options(fn: str, args: tuple) -> tuple[list, bool]:
        """
        Split cellfun's inputs from its trailing 'Name', value options. A name
        may be shortened, as in the common ``'uni', 0``; a short one counts only
        after an input and with a value, since ``arrayfun`` takes char data too.
        """
        inputs, uniform = list(args), True
        for k, a in enumerate(args):
            name = _option_name(a)
            if name and (a.lower() == name
                         or k > 0 and (len(args) - k) % 2 == 0):
                inputs, options = list(args[:k]), args[k:]
                break
        else:
            options = ()
        if len(options) % 2:
            raise MatlabError(f"{fn}: every option name needs a value.")
        for name, value in zip(options[0::2], options[1::2], strict=False):
            key = _option_name(name)
            if key == "uniformoutput":
                uniform = bool(np.all(_as_array(value)))
            elif key == "errorhandler":
                raise MatlabError(f"{fn}'s 'ErrorHandler' option is not "
                                  f"supported in Evans; use try/catch in "
                                  f"the function instead.")
            else:
                raise MatlabError(f"{fn}: unknown option '{name}'.")
        if not inputs:
            raise MatlabError("Not enough input arguments.")
        return inputs, uniform

    def _map(self, fn: str, func, inputs: list, uniform: bool,
             nargout: int, wrap_cells: bool = False):
        if isinstance(func, str):
            func = self.rt.lookup(func, {}, {})
        if not callable(func):
            raise MatlabError(f"{fn}: the first input must be a function "
                              f"handle.")
        shape = _shape(inputs[0])
        dims = _dims_of(inputs[0])
        for k, x in enumerate(inputs[1:], 3):
            if _dims_of(x) != dims:
                raise MatlabError(
                    f"All of the input arguments must be of the same size "
                    f"and shape.\nPrevious inputs had size "
                    f"{shape[0]}×{shape[1]}; input #{k} has size "
                    f"{_shape(x)[0]}×{_shape(x)[1]}.",
                    f"MATLAB:{fn}:ArgumentDimensionMismatch")
        columns = []
        for x in inputs:
            items = _elements(x)
            if wrap_cells and isinstance(x, Cell) \
                    and not isinstance(x, StrArray):
                items = [Cell([v]) for v in items]
            columns.append(items)
        count = max(nargout, 1)
        results = []                      # one tuple of outputs per element
        for i in range(shape[0] * shape[1]):
            out = self.rt.call(func, tuple(col[i] for col in columns),
                               nargout=nargout)
            results.append(self.rt.unpack(out, count) if count > 1
                           else (out,))
        if nargout == 0 and results and all(r[0] is None for r in results):
            return None
        outputs = [self._collect(fn, [r[j] for r in results], shape, j,
                                 uniform) for j in range(count)]
        if len(dims) > 2 and math.prod(dims) == len(results):
            outputs = [_unfold(o, dims) for o in outputs]    # 2×3×2, not 2×6
        return tuple(outputs) if count > 1 else outputs[0]

    @staticmethod
    def _collect(fn: str, values: list, shape: tuple[int, int], j: int,
                 uniform: bool):
        """Output ``j`` of every call, shaped as the input."""
        if not uniform:
            out = Cell(values, rows=shape[0])
            if not values and shape != (0, 0):
                out.empty_dims = tuple(shape)
            return out
        if not values:
            return np.zeros(shape)
        kind = None
        picked = []
        for i, v in enumerate(values, 1):
            got = _classify(v)
            if got is None:
                raise MatlabError(
                    f"Non-scalar in Uniform output, at index {i}, output "
                    f"{j + 1}.\nSet 'UniformOutput' to false.",
                    f"MATLAB:{fn}:NotAScalarOutput")
            if kind is not None and got[0] != kind:
                raise MatlabError(
                    f"Mismatch in type of outputs, at index {i}, output "
                    f"{j + 1} ({got[0]} versus {kind}).\nSet "
                    f"'UniformOutput' to false.",
                    f"MATLAB:{fn}:MismatchInOutputTypes")
            kind = got[0]
            picked.append(got[1])
        if kind in nt.INTS or kind == "single":
            a = np.array(picked, dtype=picked[0].dtype)
            a = a.reshape(shape, order="F") if len(picked) != 1 or shape != (1, 1) \
                else a.reshape(1, 1)
            return a[0, 0] if a.size == 1 else a
        if kind == "logical":
            return _shaped_numbers(picked, shape, bool)
        if kind == "double":
            dtype = complex if any(isinstance(v, complex) for v in picked) \
                else float
            return _shaped_numbers(picked, shape, dtype)
        if kind == "string":
            return picked[0] if len(picked) == 1 else _mr._shaped(
                _mr.StrArray(picked), shape)
        if kind == "char":
            if shape[0] > 1:
                raise MatlabError("Evans has no multi-row char arrays; set "
                                  "'UniformOutput' to false for a cell.")
            return "".join(picked)
        fields = set(picked[0])
        if any(set(s) != fields for s in picked):
            raise MatlabError("Concatenation of structures requires the same "
                              "field names.")
        return _struct_array(picked, shape)

    def _cellfun_legacy(self, name: str, inputs: list):
        c, extra = inputs[0], inputs[1:]
        if not isinstance(c, Cell):
            raise MatlabError("cellfun: the second input must be a cell "
                              "array.")
        shape = c.dims
        if name in ("size", "isclass"):
            if len(extra) != 1:
                raise MatlabError(f"cellfun('{name}', c, ...) needs one more "
                                  f"input.")
            arg = extra[0]
        elif extra:
            raise MatlabError("Too many input arguments.")
        if name == "isempty":
            out = [_numel(v) == 0 for v in c]
        elif name == "islogical":
            out = [self.f_class(v) == "logical" for v in c]
        elif name == "isreal":
            out = [not isinstance(v, (Cell, Mapping, StructArray))
                   and bool(self.f_isreal(v)) for v in c]
        elif name == "isclass":
            out = [self.f_class(v) == arg for v in c]
        elif name == "length":
            out = [float(self.f_length(v)) for v in c]
        elif name == "ndims":
            out = [2.0] * len(c)
        elif name == "prodofsize":
            out = [float(_numel(v)) for v in c]
        else:                                                # size
            k = int(arg)
            out = [float(_shape(v)[k - 1]) if k <= 2 else 1.0 for v in c]
        dtype = bool if name.startswith("is") else float
        return _shaped_numbers(out, shape, dtype)

    # ── cells ↔ matrices and structs ────────────────────────────

    def f_cell2mat(self, c):
        if not isinstance(c, Cell):
            raise MatlabError("cell2mat: the input must be a cell array.",
                              "MATLAB:cell2mat:InvalidInput")
        if not len(c):
            return np.zeros((0, 0))
        first = c[0]
        if isinstance(first, Cell) or not (
                isinstance(first, (str, np.ndarray, Mapping, StructArray))
                or _is_number(first)):
            raise MatlabError("CELL2MAT does not support cell arrays "
                              "containing cell arrays or objects.",
                              "MATLAB:cell2mat:UnsupportedCellContent")
        kind = self.f_class(first)
        if any(self.f_class(v) != kind for v in c):
            raise MatlabError("All contents of the input cell array must be "
                              "of the same data type.",
                              "MATLAB:cell2mat:MixedDataTypes")
        if kind == "struct":
            raise MatlabError("cell2mat of a cell of structs is not "
                              "supported in Evans; index the cell instead.")
        rows = []
        for row in c.grid():
            blocks = [self._block(v) for v in row]
            blocks = [b for b in blocks if b.size or b.shape != (0, 0)]
            if blocks:
                if len({b.shape[0] for b in blocks}) > 1:
                    raise MatlabError("Dimensions of arrays being "
                                      "concatenated are not consistent.")
                rows.append(np.hstack(blocks))
        rows = [r for r in rows if r.size or r.shape != (0, 0)]
        if not rows:
            return "" if kind == "char" else np.zeros((0, 0))
        if len({r.shape[1] for r in rows}) > 1:
            raise MatlabError("Dimensions of arrays being concatenated are "
                              "not consistent.")
        out = np.vstack(rows)
        if kind == "char":
            if out.shape[0] > 1:
                raise MatlabError("Evans has no multi-row char arrays; this "
                                  "cell2mat would make one.")
            return "".join(chr(int(v)) for v in out.reshape(-1))
        result = _normalise(out)
        return _scalar(result) if not isinstance(result, np.ndarray) \
            else result

    @staticmethod
    def _block(v) -> np.ndarray:
        if isinstance(v, str):
            return np.array([[ord(ch) for ch in v]], dtype=float) if v \
                else np.zeros((0, 0))
        a = _as_array(v)
        if a.ndim == 1 and a.size == 0:
            return np.zeros((0, 0), dtype=a.dtype)
        return _as2d(a)

    def f_struct2cell(self, s):
        if isinstance(s, Struct):
            return Cell(s.values(), rows=len(s))
        if not isinstance(s, StructArray):
            raise MatlabError("struct2cell: the input must be a struct.")
        r, n = _shape(s)
        fields = list(s[0]) if len(s) else []
        if r * n == 1:
            return Cell(s[0].values(), rows=len(fields))
        if n > 1:
            raise MatlabError(
                f"struct2cell of a 1×{n} struct array is {len(fields)}×1×{n} "
                f"in MATLAB, and Evans supports 2-D arrays only; convert one "
                f"element at a time, struct2cell(s(k)).")
        # An m×1 struct array: one column of values per element.
        return Cell((e[f] for e in s for f in fields), rows=len(fields))

    def f_cell2struct(self, c, fields, dim=1):
        if not isinstance(c, Cell):
            raise MatlabError("cell2struct: the first input must be a cell "
                              "array.")
        names = _names(fields, "cell2struct")
        dim = int(dim)
        if dim not in (1, 2):
            raise MatlabError("Evans supports matrices (2-D) only; dim must "
                              "be 1 or 2.")
        grid = c.grid() if len(c) else []
        r, n = c.dims
        if dim == 2:                       # fields along the rows instead
            grid = [list(col) for col in zip(*grid, strict=False)] if grid else []
            r, n = n, r
        if len(names) != r:
            raise MatlabError("Number of field names must match number of "
                              "fields in new structure.",
                              "MATLAB:cell2struct:ArgDimensionMismatch")
        if len(set(names)) != len(names):
            raise MatlabError("Duplicate field names are not allowed.")
        items = [Struct({f: grid[i][j] for i, f in enumerate(names)})
                 for j in range(n)]
        # MATLAB's result is an n×1 column of structs.
        return items[0] if n == 1 else StructArray(items, rows=n)

    # ── struct fields ───────────────────────────────────────────

    def f_rmfield(self, s, fields):
        names = _names(fields, "rmfield")
        elems = [s] if isinstance(s, Struct) else (
            list(s) if isinstance(s, StructArray) else None)
        if elems is None:
            raise MatlabError("rmfield: the first input must be a struct.")
        present = list(elems[0]) if elems else []
        for f in names:
            if f not in present:
                raise MatlabError(f"A field named '{f}' doesn't exist.",
                                  "MATLAB:rmfield:InvalidFieldname")
        out = [Struct({k: v for k, v in e.items() if k not in names})
               for e in elems]
        return out[0] if isinstance(s, Struct) else StructArray(
            out, rows=_shape(s)[0])

    @_nargout
    def f_orderfields(self, s, order=None, nargout=1):
        elems = [s] if isinstance(s, Struct) else (
            list(s) if isinstance(s, StructArray) else None)
        if elems is None:
            raise MatlabError("orderfields: the first input must be a "
                              "struct.")
        fields = list(elems[0]) if elems else []
        if order is None:
            new = sorted(fields)              # code order: 'B' before 'a'
        elif isinstance(order, (Struct, StructArray)):
            new = list(order if isinstance(order, Struct) else
                       (order[0] if len(order) else {}))
        elif isinstance(order, Cell):
            new = _names(order, "orderfields")
        else:
            perm = [int(v) for v in np.asarray(order, dtype=float).ravel()]
            if sorted(perm) != list(range(1, len(fields) + 1)):
                raise MatlabError("orderfields: the permutation must contain "
                                  "each field's position exactly once.",
                                  "MATLAB:orderfields:InvalidPermutation")
            new = [fields[k - 1] for k in perm]
        if sorted(new) != sorted(fields):
            raise MatlabError("orderfields: the new order must name exactly "
                              "the fields of the struct, each once.",
                              "MATLAB:orderfields:InvalidFieldNames")
        out = [Struct({f: e[f] for f in new}) for e in elems]
        result = out[0] if isinstance(s, Struct) else StructArray(
            out, rows=_shape(s)[0])
        if nargout < 2:
            return result
        perm = np.array([[fields.index(f) + 1.0] for f in new]) \
            if new else np.zeros((0, 1))
        perm = _normalise(perm)
        return result, _scalar(perm) if not isinstance(perm, np.ndarray) \
            else perm

    def f_isfield(self, s, name):
        fields = (list(s) if isinstance(s, Mapping) else
                  (list(s[0]) if len(s) else list(s.fields))
                  if isinstance(s, StructArray) else None)
        if isinstance(name, Cell):
            hits = [fields is not None and isinstance(n, str) and n in fields
                    for n in name]
            return _shaped_numbers(hits, name.dims, bool)
        return fields is not None and isinstance(name, str) and name in fields

    def f_getfield(self, s, *path):
        if not path:
            raise MatlabError("Not enough input arguments.")
        value = s
        for name in path:
            if not isinstance(name, str):
                raise MatlabError("getfield with index arguments {i} is not "
                                  "supported in Evans; index the struct "
                                  "directly, s(i).name.")
            if isinstance(value, StructArray) and len(value) != 1:
                raise MatlabError("getfield of a struct array is not "
                                  "supported in Evans; use s(k).name.")
            value = self.rt.field(value, name)
        return value

    def f_setfield(self, s, *args):
        if len(args) < 2:
            raise MatlabError("Not enough input arguments.")
        *path, value = args
        if not all(isinstance(p, str) for p in path):
            raise MatlabError("setfield with index arguments {i} is not "
                              "supported in Evans; assign s(i).name = v.")
        if isinstance(s, StructArray) and len(s) != 1:
            raise MatlabError("setfield of a struct array is not supported "
                              "in Evans; use s(k).name = v.")
        return self.rt.assign(s, [(".", p) for p in path], value)

    def f_iscellstr(self, x):
        return _is_cellstr(x)

    @_nargout
    def f_deal(self, *args, nargout=1):
        count = max(nargout, 1)
        if len(args) == 1:
            values = (args[0],) * count
        elif len(args) == count:
            values = args
        else:
            raise MatlabError("The number of outputs should match the number "
                              "of inputs.", "MATLAB:deal:narginchk")
        values = tuple(copy.copy(v) for v in values)
        return values if count > 1 else values[0]

    # ── comparisons ─────────────────────────────────────────────

    def f_isequal(self, a, b, *more):
        others = (b,) + more
        return all(_equal(a, x, False) for x in others)

    def f_isequaln(self, a, b, *more):
        others = (b,) + more
        return all(_equal(a, x, True) for x in others)

    # ── sets ────────────────────────────────────────────────────

    @_nargout
    def f_union(self, a, b, *options, nargout=1):
        return _restring_like(_set_operation("union", a, b, options, nargout),
                         a, b)

    @_nargout
    def f_intersect(self, a, b, *options, nargout=1):
        return _restring_like(_set_operation("intersect", a, b, options, nargout),
                         a, b)

    @_nargout
    def f_setdiff(self, a, b, *options, nargout=1):
        return _restring_like(_set_operation("setdiff", a, b, options, nargout),
                         a, b)

    @_nargout
    def f_ismember(self, a, s, *options, nargout=1):
        rows = False
        for opt in options:
            if isinstance(opt, str) and opt.lower() == "rows":
                rows = True
            else:
                raise MatlabError(f"ismember: option '{opt}' is not "
                                  f"supported in Evans.")
        if isinstance(a, Cell) or isinstance(s, Cell):
            if rows:
                raise MatlabError("ismember: 'rows' does not apply to cell "
                                  "arrays.")
            tf, loc = self._ismember_text(a, s)
        elif rows:
            tf, loc = self._ismember_rows(a, s)
        else:
            x, y = _codes(a), _codes(s)
            if x is None or y is None:
                raise MatlabError("ismember: inputs must be numeric, logical, "
                                  "char or cell arrays of character "
                                  "vectors.")
            flat = y.reshape(-1, order="F")
            hits = []
            for v in x.reshape(-1, order="F"):
                where = np.nonzero(flat == v)[0]      # NaN matches nothing
                hits.append(int(where[0]) + 1 if where.size else 0)
            shape = _shape(a)
            tf = _shaped_numbers([h > 0 for h in hits], shape, bool)
            loc = _shaped_numbers([float(h) for h in hits], shape, float)
        return (tf, loc) if nargout >= 2 else tf

    @staticmethod
    def _ismember_text(a, s):
        def bad():
            return MatlabError(
                f"Input A of class {'cell' if isinstance(a, Cell) else 'char'}"
                f" and input B of class "
                f"{'cell' if isinstance(s, Cell) else 'char'} must be cell "
                f"arrays of character vectors, unless one is a character "
                f"vector.", "MATLAB:ISMEMBER:InputClass")
        if isinstance(s, str):
            s = Cell([s])
        if not _is_cellstr(s):
            raise bad()
        lookup = list(s)
        if isinstance(a, str):
            k = lookup.index(a) + 1 if a in lookup else 0
            return k > 0, k
        if not _is_cellstr(a):
            raise bad()
        hits = [lookup.index(v) + 1 if v in lookup else 0 for v in a]
        shape = a.dims
        return (_shaped_numbers([h > 0 for h in hits], shape, bool),
                _shaped_numbers([float(h) for h in hits], shape, float))

    @staticmethod
    def _ismember_rows(a, s):
        x, y = _codes(a), _codes(s)
        if x is None or y is None:
            raise MatlabError("ismember: 'rows' needs numeric, logical or "
                              "char matrices.")
        if x.shape[1] != y.shape[1] and x.size and y.size:
            raise MatlabError("A and S must have the same number of columns.",
                              "MATLAB:ISMEMBER:AandBColnumAgree")
        hits = []
        for row in x:
            where = [k for k, other in enumerate(y) if np.array_equal(row,
                                                                     other)]
            hits.append(where[0] + 1 if where else 0)
        shape = (len(hits), 1)
        return (_shaped_numbers([h > 0 for h in hits], shape, bool),
                _shaped_numbers([float(h) for h in hits], shape, float))
