"""
Integer and single types.
=========================
MATLAB's ``int8`` … ``uint64`` and ``single``, on numpy's own integer and
float32 dtypes. A value is of one of these classes exactly when it is a numpy
integer scalar or array, or a float32 one. Everything else numeric is
``double`` (a Python number or a float64 array) or ``logical`` (bool).

Arithmetic is done in double and then cast back, with MATLAB's rules: round
half away from zero, saturate at the type's limits, ``NaN`` becomes 0. A
64-bit value past a double's 53 bits is worked out in whole numbers instead
(:func:`exact_binary`, :func:`exact_function`). Two
different integer classes cannot meet in an operator, nor an integer and a
single; an integer meets a double and stays an integer.

The library functions know nothing of this: :func:`finish` runs after each
call and turns any integer a function leaked (``find`` returns numpy
``int64``) back into a double, unless the function is one of those that keep
their input's class (``sum``, ``abs``, ``max`` …) or builds a typed value.
"""

from __future__ import annotations

import operator
from fractions import Fraction

import numpy as np

INT_NAMES = ("int8", "int16", "int32", "int64",
             "uint8", "uint16", "uint32", "uint64")
INTS = {n: np.dtype(n) for n in INT_NAMES}
_BY_DTYPE = {dt: n for n, dt in INTS.items()}
_SINGLE = np.dtype("float32")

#: Functions whose result has the class of their numeric input.
KEEP = frozenset("""
abs sum prod cumsum cumprod max min sort unique flip fliplr flipud reshape
repmat diag mod rem floor ceil round fix sign real imag conj diff circshift
triu tril horzcat vertcat cat transpose ctranspose fftshift ifftshift
idivide bitand bitor bitxor bitshift bitcmp rot90 union intersect setdiff
median plus minus times rdivide ldivide mtimes mrdivide mldivide power mpower
uminus uplus permute squeeze mode cummax cummin nonzeros kron gcd lcm
rgb2gray im2gray imcrop imresize
""".split())

#: Functions whose result is ``single`` for a ``single`` input (and double
#: for an integer one): the floating-point maths.
SINGLE_KEEP = frozenset("""
sqrt exp log log10 log2 sin cos tan asin acos atan atan2 sinh cosh tanh
hypot angle deg2rad rad2deg mean std var dot norm trapz cumtrapz polyval
interp1 linspace cross det inv eig svd expm conv filter polyfit roots gamma
factorial
""".split())

#: Functions that read a logical argument as the numbers 0 and 1 (and so give
#: a double): ``abs(true)`` is 1, ``diff(logical([1 0 1]))`` is ``[-1 1]``.
LOGICAL_DOUBLE = frozenset("""
abs diff real imag conj floor ceil round fix cumsum cumprod
""".split())

#: Functions that run on the values in double, then cast back (so ``abs`` of
#: ``int8(-128)`` saturates instead of wrapping).
COMPUTE = frozenset("""
abs sum prod cumsum cumprod mod rem diff sign real imag conj floor ceil
round fix
""".split())

#: Functions that make typed values out of untyped inputs.
BUILD = frozenset(list(INT_NAMES) + """
single double logical cast zeros ones eye randi intmax intmin realmax realmin
flintmax eps typecast audioread fread nan NaN inf Inf tic rand randn
cellfun arrayfun imread
""".split())


def num_class(x) -> str | None:
    """The integer or single class name of ``x``, else ``None``."""
    if isinstance(x, (np.ndarray, np.generic)):
        dt = x.dtype
        if dt in _BY_DTYPE:
            return _BY_DTYPE[dt]
        if dt == _SINGLE or dt == np.dtype("complex64"):
            return "single"
    return None


def is_typed(x) -> bool:
    return num_class(x) is not None


def is_int(x) -> bool:
    return num_class(x) in INTS


def dominant(values) -> str | None:
    """The class an operation on ``values`` yields (the first integer wins)."""
    classes = [num_class(v) for v in values]
    for c in classes:
        if c in INTS:
            return c
    return "single" if "single" in classes else None


def check_pair(a, b, opname: str = "+", single: bool = True) -> str | None:
    """The result class of ``a op b``. Two integer classes are an error,
    and so is an integer with a single: an integer only combines with its
    own class or a double. ``single=False`` lets a single through, for
    the comparisons. (``single(1) + int8(1)`` is the
    error MATLAB:mixedClasses.)"""
    from .matlab_runtime import MatlabError
    ca, cb = num_class(a), num_class(b)
    other = set(INTS) | {"single"} if single else set(INTS)
    if ca != cb and (ca in INTS and cb in other or cb in INTS and ca in other):
        raise MatlabError(
            f"Binary operator '{opname}' not supported for integer classes "
            f"'{ca}' and '{cb}'. Integers can only be combined with "
            f"integers of the same class, or scalars of type double.",
            "MATLAB:UndefinedFunction")
    return dominant((a, b))


def to_double(x):
    """``x`` as float64 (or complex128), for arithmetic done in double."""
    if isinstance(x, np.ndarray):
        return x.astype(complex if np.iscomplexobj(x) else float)
    if isinstance(x, np.generic):
        return complex(x) if np.iscomplexobj(x) else float(x)
    return x


def _round_away(f):
    return np.trunc(f + np.copysign(0.5, f))


def cast(x, name: str):
    """``x`` converted to class ``name`` the way MATLAB does it."""
    if name == "double":
        a = np.asarray(x)
        if a.dtype == bool or a.dtype.kind in "iuf":
            a = a.astype(float)
        elif a.dtype.kind == "c":
            a = a.astype(complex)
        return a.item() if a.ndim == 0 else a
    a = np.asarray(x)
    if a.dtype.kind == "U":
        a = np.array([ord(c) for c in str(a)], dtype=float)
    if a.dtype == object and not (name in INTS and all(
            type(v) is int for v in a.reshape(-1))):
        a = a.astype(float)
    if name == "single":
        out = a.astype(np.complex64 if a.dtype.kind == "c" else np.float32)
        return out[()] if out.ndim == 0 else out
    dt = INTS[name]
    info = np.iinfo(dt)
    if a.dtype.kind in "iuO":
        lo, hi = int(info.min), int(info.max)
        if a.dtype != object and a.dtype.itemsize <= 4 and dt.itemsize <= 4:
            out = np.clip(a.astype(np.int64), lo, hi).astype(dt)
        else:
            flat = [min(max(int(v), lo), hi) for v in a.reshape(-1)]
            out = np.array(flat, dtype=dt).reshape(a.shape)
    else:
        f = a.real.astype(float) if a.dtype.kind == "c" else a.astype(float)
        f = np.where(np.isnan(f), 0.0, _round_away(f))
        lo, hi = float(info.min), float(info.max)
        over = f >= hi
        under = f <= lo
        safe = np.where(over | under, 0.0, f)
        out = safe.astype(dt)
        out = np.where(over, info.max, np.where(under, info.min, out)) \
            .astype(dt)
    return out[()] if out.ndim == 0 else out


# ── 64-bit integers past a double's 53 bits ─────────────────────

#: Below this a double holds a whole number, and the rounded quotient of two.
_SAFE = 2 ** 52


def _largest(x) -> float:
    a = np.asarray(x)
    return max(abs(float(a.max())), abs(float(a.min()))) if a.size else 0.0


def wide(*xs) -> bool:
    """Is one of these a 64-bit integer that a double may not hold?"""
    return any(num_class(x) in ("int64", "uint64") and _largest(x) > _SAFE
               for x in xs)


def exact_values(x):
    """``x`` as an array of exact Python numbers, or ``None`` for one that
    has none (text, complex, ``NaN``, ``Inf``)."""
    a = np.asarray(x)
    if a.dtype.kind in "iub":
        return a.astype(object) + 0
    if a.dtype.kind != "f" or not np.isfinite(a).all():
        return None
    a = a.astype(float)
    if (a == np.trunc(a)).all():
        return np.frompyfunc(int, 1, 1)(a) + 0 if a.ndim else np.array(int(a), object)
    return np.frompyfunc(Fraction, 1, 1)(a) if a.ndim else np.array(Fraction(float(a)), object)


def _nearest(v) -> int:
    """A whole number: half away from zero, as every cast here rounds."""
    if type(v) is int:
        return v
    v = Fraction(v)
    q = (2 * abs(v.numerator) + v.denominator) // (2 * v.denominator)
    return q if v >= 0 else -q


def _quotient(rounding):
    def divide(a, b):
        if not b:
            return 0 if not a else (1 << 80 if a > 0 else -(1 << 80))   # saturates
        return rounding(Fraction(a) / Fraction(b))
    return divide


def _trunc_rem(a, b):
    return (abs(a) % abs(b)) * (1 if a >= 0 else -1) if b else 0


_BINARY = {
    "plus": operator.add, "minus": operator.sub,
    "times": operator.mul, "rdivide": _quotient(_nearest),
    "ldivide": lambda a, b: _quotient(_nearest)(b, a),
    "mod": lambda a, b: a % b if b else a, "rem": _trunc_rem,
    "fix": _quotient(int), "round": _quotient(_nearest),
    "floor": _quotient(lambda v: v.numerator // v.denominator),
    "ceil": _quotient(lambda v: -(-v.numerator // v.denominator)),
}


def exact_binary(name: str, a, b, cls: str):
    """
    ``a op b`` of class ``cls`` (64 bits) in exact arithmetic, for the
    operators and ``mod``, ``rem`` and ``idivide``'s four roundings. ``None``
    when a double does it as well, or cannot be replaced (``NaN``, ``Inf``).
    """
    if cls not in ("int64", "uint64"):
        return None
    size = (_largest(a) * _largest(b) if name == "times"
            else _largest(a) + _largest(b))
    if size <= _SAFE and not wide(a, b):
        return None
    x, y = exact_values(a), exact_values(b)
    if x is None or y is None:
        return None
    out = np.asarray(np.frompyfunc(lambda p, q: _nearest(_BINARY[name](p, q)), 2, 1)(
        x, y), object)
    return cast(out, cls)


def exact_function(name: str, args: tuple):
    """The arguments of ``cumsum``, ``diff`` … as exact numbers, when a
    double would lose digits; else as doubles."""
    total = {"cumsum": np.sum, "cumprod": np.prod}.get(name)
    if name in ("sum", "prod", "mod", "rem") or not wide(args[0]) and not (
            total and num_class(args[0]) in ("int64", "uint64")
            and total(np.abs(to_double(args[0]))) > _SAFE):
        return tuple(to_double(a) for a in args)
    return (np.asarray(args[0]).astype(object),) + tuple(
        to_double(a) for a in args[1:])


#: Past this a double no longer holds every whole number.
_FLINT = 2 ** 53


def whole(x):
    """
    A computed whole number as the double it would be: a Python int stays
    exact however large, so a factorial in a loop never reached Inf and
    ``x + 1 == x`` was false at 2^53.
    """
    if type(x) is int and not -_FLINT <= x <= _FLINT:
        try:
            return float(x)
        except OverflowError:
            return float("inf") if x > 0 else float("-inf")
    return x


def plain(x):
    """What a library function leaked, back to a double."""
    if type(x) is int:
        return whole(x)
    if isinstance(x, np.generic):
        if x.dtype in _BY_DTYPE:
            return int(x)
        if x.dtype == _SINGLE:
            return float(x)
    elif isinstance(x, np.ndarray):
        if x.dtype in _BY_DTYPE or x.dtype == _SINGLE:
            return x.astype(float)
    elif type(x) is tuple:
        return tuple(plain(v) for v in x)
    return x


def finish(name: str, args: tuple, result):
    """
    Settle the class of a library function's result: see the module's
    docstring.
    """
    if name in BUILD:
        return result
    typed = [a for a in args if is_typed(a)]
    if not typed:
        return plain(result)
    if name in KEEP:
        cls = dominant(typed)
        if name in ("sum", "prod") and cls in INTS:
            # MATLAB sums and multiplies integers into a
            # double, without saturating: sum(int8([100 100])) is 200.
            return plain(result)
        if type(result) is tuple:
            return (_keep(result[0], cls),) + tuple(
                plain(r) for r in result[1:])
        return _keep(result, cls)
    if name in SINGLE_KEEP and dominant(typed) == "single":
        if type(result) is tuple:
            return tuple(_keep(r, "single") for r in result)
        return _keep(result, "single")
    return plain(result)


def _keep(value, cls: str):
    if isinstance(value, (np.ndarray, np.generic, int, float, complex)) \
            and not isinstance(value, (bool, np.bool_)):
        if isinstance(value, np.ndarray) and value.dtype == bool:
            return value
        return cast(value, cls)
    return value


def intlimits(name: str) -> tuple[int, int]:
    info = np.iinfo(INTS[name])
    return int(info.min), int(info.max)
