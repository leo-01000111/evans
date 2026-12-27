"""
More symbolic maths: vector calculus, sums, assumptions, matrices.
==================================================================
The second half of :mod:`.symbolic`, with the same conventions: every
function takes the runtime first; :data:`OVERLOADS` take over from a numeric
function when an argument is symbolic, :data:`NEW` have no numeric twin.

``assume(x > 0)`` holds for ``x`` wherever it already is, which SymPy's
symbols cannot do: an assumption is part of the symbol there. So it is kept
in a table by name, and the functions it matters to (:data:`ASSUMING`) are
run on the formula with the assumed symbols in place of the plain ones,
which come back in the answer.
"""

from __future__ import annotations

import functools
import itertools

import numpy as np
import sympy as sp

from . import symbolic as _s
from .matlab_runtime import (
    Cell,
    MatlabError,
    Struct,
    _as2d,
    _as_text,
    _normalise,
    _numel,
    _scalar_of,
)
from .symbolic import (
    Sym,
    _as_var,
    _default_var,
    _is_var,
    _map,
    derivative,
    is_sym,
    symvar,
    to_double,
    to_expr,
    to_sym,
)


def _variables(f: Sym, given) -> list:
    """The variables asked for, or all those of ``f`` in MATLAB's order."""
    if given is None:
        return symvar(f)
    return [_as_var(v) for v in _s._items(given)]


def _columns_of(entries: list) -> Sym:
    return Sym(sp.ImmutableMatrix(len(entries), 1, entries))


# ──────────────────────────────────────────────────────────────
#  Vector calculus
# ──────────────────────────────────────────────────────────────

def jacobian(rt, f, v=None):
    f = to_sym(f)
    return Sym(sp.ImmutableMatrix([[derivative(e, x) for x in _variables(f, v)]
                                   for e in f.matrix()]))


def gradient(rt, f, v=None):
    f = to_sym(f)
    if f.is_matrix:
        raise MatlabError("gradient: the symbolic input must be a scalar.")
    return _columns_of([derivative(f.expr, x) for x in _variables(f, v)])


def hessian(rt, f, v=None):
    f = to_sym(f)
    names = _variables(f, v)
    return Sym(sp.ImmutableMatrix([[derivative(f.expr, a, b) for b in names]
                                   for a in names]))


def laplacian(rt, f, v=None):
    f = to_sym(f)
    return Sym(sum((derivative(f.expr, x, 2) for x in _variables(f, v)),
                   sp.Integer(0)))


def divergence(rt, V, v=None):
    V = to_sym(V)
    names = _variables(V, v)
    field = list(V.matrix())
    if len(field) != len(names):
        raise MatlabError("divergence: give as many variables as the field "
                          "has components.")
    return Sym(sum((derivative(e, x) for e, x in zip(field, names, strict=True)),
                   sp.Integer(0)))


def curl(rt, V, v=None):
    V = to_sym(V)
    names = _variables(V, v)
    field = list(V.matrix())
    if len(field) != 3 or len(names) != 3:
        raise MatlabError("curl needs a field of 3 components and 3 "
                          "variables.")
    (a, b, c), (x, y, z) = field, names
    return _columns_of([derivative(c, y) - derivative(b, z),
                        derivative(a, z) - derivative(c, x),
                        derivative(b, x) - derivative(a, y)])


# ──────────────────────────────────────────────────────────────
#  Sums, polynomials, equations
# ──────────────────────────────────────────────────────────────

def _range(f: Sym, args) -> tuple:
    args = list(args)
    var = _as_var(args.pop(0)) if args and (
        _is_var(args[0]) and len(args) != 2 or isinstance(args[0], str)) \
        else _default_var(f.expr, "k" if f.expr.has(sp.Symbol("k")) else None)
    if len(args) == 1 and _numel(args[0]) == 2:
        args = _s._items(args[0])
    if len(args) not in (0, 2):
        raise MatlabError("Give both bounds, or neither.")
    return var, [to_expr(a) for a in args]


def symsum(rt, f, *args):
    """``symsum(f, k, a, b)``; without bounds, the indefinite sum."""
    f = to_sym(f)
    var, bounds = _range(f, args)
    if bounds:
        return _map(f, lambda e: _s._tidy(
            sp.summation(e, (var, *bounds))))

    def indefinite(e):
        # F with F(k + 1) - F(k) = f(k), and no constant term.
        n = sp.Dummy("n", integer=True, positive=True)
        total = sp.summation(e, (var, 0, n - 1)).subs(n, var)
        if total.has(sp.Sum):
            raise MatlabError("symsum: no closed form was found.")
        return sp.expand(total)
    return _map(f, indefinite)


def symprod(rt, f, *args):
    f = to_sym(f)
    var, bounds = _range(f, args)
    if not bounds:
        raise MatlabError("symprod needs both bounds.")
    return _map(f, lambda e: sp.simplify(sp.product(e, (var, *bounds))))


def coeffs(rt, p, *args, nargout=1):
    """
    ``c = coeffs(p)``, lowest power first and without the zeros;
    ``[c, t] = coeffs(p)`` and ``coeffs(p, 'All')`` go highest first.
    """
    p = to_sym(p)
    every = any(isinstance(a, str) and a.lower() == "all" for a in args)
    rest = [a for a in args if not (isinstance(a, str)
                                    and a.lower() == "all")]
    names = _variables(p, rest[0] if rest else None)
    if not names:
        return (p, Sym(1)) if nargout >= 2 else p
    try:
        poly = sp.Poly(sp.expand(p.expr), *names)
    except sp.PolynomialError:
        raise MatlabError("The first argument must be a polynomial.") \
            from None
    terms = poly.terms()
    if every and len(names) == 1:
        found = dict(terms)
        terms = [((k,), found.get((k,), sp.Integer(0)))
                 for k in range(poly.degree(), -1, -1)]
    if nargout < 2 and not every:
        terms = terms[::-1]
    row = Sym(sp.ImmutableMatrix([[c for _m, c in terms]]))
    if nargout < 2:
        return row
    return row, Sym(sp.ImmutableMatrix([[sp.prod(
        x ** k for x, k in zip(names, m, strict=True)) for m, _c in terms]]))


def charpoly(rt, A, x=None):
    """The characteristic polynomial: its coefficients, or in ``x``."""
    numeric = not is_sym(A)
    m = _s._square(A)
    lam = sp.Dummy("lam")
    poly = m.charpoly(lam)
    if x is not None:
        v, terms = _as_var(x), poly.all_coeffs()
        return Sym(sum(c * v ** (len(terms) - 1 - k)
                       for k, c in enumerate(terms)))
    out = Sym(sp.ImmutableMatrix([poly.all_coeffs()]))
    return to_double(out) if numeric else out


def equations_to_matrix(rt, *args, nargout=1):
    """``[A, b] = equationsToMatrix(eqns, vars)``: linear equations."""
    items = [e for a in args for e in _s._items(a)]
    eqs = [to_expr(a) for a in items if not _is_var(a)]
    names = [_as_var(a) for a in items if _is_var(a)]
    eqs = [e.lhs - e.rhs if isinstance(e, sp.Equality) else e for e in eqs]
    if not names:
        names = symvar(Sym(sp.ImmutableMatrix([eqs])))
    try:
        A, b = sp.linear_eq_to_matrix(eqs, names)
    except Exception:                       # NonlinearError  # noqa: BLE001
        raise MatlabError("Unable to convert to matrix form because the "
                          "system does not seem to be linear.") from None
    return (Sym(A), Sym(b)) if nargout >= 2 else Sym(A)


def vpasolve(rt, eqs, *args, nargout=1):
    """``vpasolve(eqn, x)``, ``vpasolve(eqn, x, x0)``: numbers, to 32
    digits."""
    items = [to_expr(e) for e in _s._items(eqs)]
    items = [e.lhs - e.rhs if isinstance(e, sp.Equality) else e
             for e in items]
    args = list(args)
    joined = Sym(sp.ImmutableMatrix([items]))
    names = [_as_var(v) for v in _s._items(args.pop(0))] if args \
        else symvar(joined)
    if len(names) != len(items):
        raise MatlabError("vpasolve needs as many equations as unknowns.")
    if joined.free() - set(names):
        raise MatlabError("vpasolve: the equations hold symbols besides the "
                          "unknowns. Substitute values for them first.")
    span = None
    start = None
    if args and _numel(args[0]):
        at = _as2d(np.asarray(to_double(args[0])))
        if at.shape == (len(names), 2):
            span, start = at, at.mean(axis=1)
        elif len(names) == 1 and at.size == 2:
            span, start = at.reshape(1, 2), [at.mean()]
        else:
            start = at.reshape(-1)
    if len(items) == 1:
        found = _roots(items[0], names[0], start, span)
        return found
    if start is None:
        start = [1.0] * len(names)
    try:
        got = sp.nsolve(items, names, [sp.sympify(v) for v in start],
                        prec=32)
    except (ValueError, ZeroDivisionError):
        got = None
    values = [Sym(v) for v in got] if got is not None else \
        [Sym(sp.ImmutableMatrix(0, 1, []))] * len(names)
    if nargout >= 2:
        return tuple(values[:nargout])
    return Struct({str(n): v for n, v in zip(names, values, strict=True)})


def _roots(e, x, start, span) -> Sym:
    none = Sym(sp.ImmutableMatrix(0, 1, []))

    def inside(v) -> bool:
        return span is None or (abs(sp.im(v)) < 1e-25 and
                                span[0, 0] <= sp.re(v) <= span[0, 1])
    try:
        poly = sp.Poly(sp.numer(sp.together(e)), x)
        roots = poly.nroots(n=32, maxsteps=200)
        roots = [r for r in roots if inside(r)]
        if start is not None and span is None and roots:
            roots = [min(roots, key=lambda r: abs(r - start[0]))]
        return _columns_of(roots) if roots else none
    except sp.PolynomialError:
        pass
    for x0 in ([start[0]] if start is not None
               else [0.5, 1.0, -1.0, 0.0, 3.0, -3.0, 10.0]):
        try:
            v = sp.nsolve(e, x, sp.sympify(x0), prec=32)
        except (ValueError, ZeroDivisionError, TypeError):
            continue
        if inside(v):
            return Sym(v)
    return none


def side(which: str):
    def get(rt, e):
        e = to_sym(e)

        def one(x):
            if not isinstance(x, sp.core.relational.Relational):
                raise MatlabError("The input must be an equation or "
                                  "inequality.")
            return getattr(x, which)
        return _map(e, one)
    return get


def children(rt, e, k=None):
    """The parts of a formula: a cell of them, or the ``k``-th."""
    e = to_sym(e)
    parts = [Sym(a) for a in (e.expr.args or (e.expr,))] \
        if not e.is_matrix else [Sym(a) for a in e.expr]
    if k is not None:
        return parts[int(_scalar_of(k)) - 1]
    return Cell(parts)


# ──────────────────────────────────────────────────────────────
#  Rewriting
# ──────────────────────────────────────────────────────────────

_TARGETS = {"exp": sp.exp, "log": sp.log, "sin": sp.sin, "cos": sp.cos,
            "tan": sp.tan, "cot": sp.cot, "sinh": sp.sinh, "cosh": sp.cosh,
            "tanh": sp.tanh, "sqrt": sp.sqrt, "heaviside": sp.Heaviside,
            "piecewise": sp.Piecewise, "gamma": sp.gamma,
            "factorial": sp.factorial, "sincos": sp.sin}


def rewrite(rt, f, target):
    word = _as_text(target).lower()
    if word not in _TARGETS:
        raise MatlabError(f"rewrite: unknown target '{target}'.")
    goal = _TARGETS[word]

    def one(e):
        if word == "sincos":
            return sp.expand(e.rewrite(sp.exp).rewrite(sp.cos)) if e.has(
                sp.exp) and not e.has(sp.sinh, sp.cosh, sp.tanh) \
                else e.replace(sp.tan, lambda a: sp.sin(a) / sp.cos(a)) \
                .replace(sp.cot, lambda a: sp.cos(a) / sp.sin(a))
        return e.rewrite(goal)
    return _map(to_sym(f), one)


def combine(rt, f, target=None, *_options):
    word = _as_text(target).lower() if target is not None else ""
    if word == "log":
        return _map(to_sym(f), lambda e: sp.logcombine(e, force=bool(
            _options)))
    if word == "sincos":
        from sympy.simplify.fu import TR8
        return _map(to_sym(f), TR8)
    return _map(to_sym(f), sp.powsimp)


def piecewise(rt, *args):
    """``piecewise(cond1, val1, cond2, val2, …, otherwise)``."""
    if len(args) < 2:
        raise MatlabError("Not enough input arguments.", "MATLAB:minrhs")
    pairs = []
    for k in range(0, len(args) - 1, 2):
        cond = args[k]
        if isinstance(cond, (bool, np.bool_)):
            cond = sp.true if cond else sp.false
        else:
            cond = to_expr(cond)
        pairs.append((to_expr(args[k + 1]), cond))
    pairs.append((to_expr(args[-1]) if len(args) % 2 else sp.nan, True))
    return Sym(sp.Piecewise(*pairs, evaluate=False) if any(
        c not in (sp.true, sp.false) for _v, c in pairs[:-1])
        else sp.Piecewise(*pairs))


def rectangular_pulse(rt, *args):
    """``rectangularPulse(a, b, x)``: 1 between ``a`` and ``b``, 1/2 at
    each end."""
    a, b, x = args if len(args) == 3 else (-sp.Rational(1, 2),
                                           sp.Rational(1, 2), args[0])
    if any(is_sym(v) for v in args):
        a, b = to_expr(a), to_expr(b)
        half = sp.S.Half
        return _map(to_sym(x), lambda e: sp.Heaviside(e - a, half)
                    - sp.Heaviside(e - b, half))
    x = np.asarray(x, float)
    return _number(np.heaviside(x - float(a), 0.5)
                   - np.heaviside(x - float(b), 0.5))


def triangular_pulse(rt, *args):
    """``triangularPulse(a, b, c, x)``: up from ``a`` to 1 at ``b``, down
    to ``c``."""
    if len(args) == 3:
        a, c, x = args
        b = _s.binary("rdivide", _s.binary("plus", a, c), 2)
    elif len(args) == 4:
        a, b, c, x = args
    else:
        a, b, c, x = -1, 0, 1, args[0]
    A, B, C = to_expr(a), to_expr(b), to_expr(c)

    def one(e):
        return sp.Piecewise(((e - A) / (B - A), (A <= e) & (e < B)),
                            ((C - e) / (C - B), (B <= e) & (e < C)),
                            (0, True))
    if any(is_sym(v) for v in args):
        return _map(to_sym(x), one)
    x = np.asarray(x, float)
    return _number(np.interp(x, [float(A), float(B), float(C)],
                             [0.0, 1.0, 0.0], left=0, right=0))


def _number(a):
    a = np.asarray(a)
    return a.item() if a.ndim == 0 else _normalise(a)


# ──────────────────────────────────────────────────────────────
#  Fourier
# ──────────────────────────────────────────────────────────────

def fourier(rt, f, *names):
    """``fourier(f, x, w)``: the integral of ``f(x) exp(-i w x)``."""
    f = to_sym(f)
    x = _as_var(names[0]) if len(names) == 2 else _default_var(f.expr, "x")
    w = _as_var(names[-1]) if names else sp.Symbol(
        "w" if str(x) != "w" else "v")
    t, k = sp.Dummy("t", real=True), sp.Dummy("k", real=True)
    return _map(f, lambda e: _finished("fourier", sp.integrate(
        (e.subs(x, t) * sp.exp(-sp.I * k * t)).rewrite(sp.exp),
        (t, -sp.oo, sp.oo), conds="none"), e, w).subs(k, w))


def ifourier(rt, F, *names):
    F = to_sym(F)
    w = _as_var(names[0]) if len(names) == 2 else _default_var(F.expr, "w")
    x = _as_var(names[-1]) if names else sp.Symbol(
        "x" if str(w) != "x" else "t")
    t, k = sp.Dummy("t", real=True), sp.Dummy("k", real=True)
    return _map(F, lambda e: _finished("ifourier", sp.integrate(
        (e.subs(w, k) * sp.exp(sp.I * k * t)).rewrite(sp.exp),
        (k, -sp.oo, sp.oo), conds="none") / (2 * sp.pi), e, x).subs(t, x))


def _finished(who: str, out, _e, _var):
    if out.has(sp.Integral, sp.nan, sp.oo, sp.zoo):
        raise MatlabError(f"{who}: Evans found no closed form for this "
                          f"transform.")
    return sp.simplify(out)


# ──────────────────────────────────────────────────────────────
#  Matrices and rounding
# ──────────────────────────────────────────────────────────────

def eig(rt, A, *more, nargout=1):
    """Exact eigenvalues; ``[V, D] = eig(A)`` with the vectors too. With a
    second matrix, the eigenvalues of ``B\\A``."""
    words = [str(w).lower() for w in more if isinstance(w, str)]
    others = [b for b in more if not isinstance(b, str)]
    m = _s._square(to_sym(A))
    _no_words("eig", words, "vector", "matrix")
    if len(others) > 1 or nargout > 2:
        raise MatlabError("eig: with symbols, Evans takes eig(A), eig(A, B) "
                          "and one or two outputs.")
    if others:
        b = _s._square(to_sym(others[0]))
        if b.shape != m.shape:
            raise MatlabError("eig(A, B) needs two square matrices of the "
                              "same size.")
        if sp.simplify(b.det()) == 0:
            raise MatlabError("eig: with symbols, the second matrix must be "
                              "invertible.")
        m = (b.inv() * m).applyfunc(sp.simplify)
    try:
        if nargout < 2:
            values = [v for v, n in m.eigenvals().items() for _k in range(n)]
            values.sort(key=sp.default_sort_key)
            if "matrix" in words:
                return Sym(sp.ImmutableMatrix(sp.diag(*values)))
            return _columns_of(values)
        found = sorted(m.eigenvects(),
                       key=lambda t: sp.default_sort_key(t[0]))
    except (sp.matrices.exceptions.MatrixError, NotImplementedError):
        raise MatlabError("eig: Evans cannot find exact eigenvalues of this "
                          "matrix. Use eig(double(A)).") from None
    vectors, values = [], []
    for value, _n, basis in found:
        for v in basis:
            vectors.append(sp.simplify(v))
            values.append(value)
    return Sym(sp.ImmutableMatrix(sp.Matrix.hstack(*vectors))), \
        _columns_of(values) if "vector" in words else \
        Sym(sp.ImmutableMatrix(sp.diag(*values)))


def _round(e):
    if e.is_number:
        return sp.sign(e) * sp.floor(sp.Abs(e) + sp.S.Half)
    return sp.Function("round")(e)


def round_(rt, x, digits=0):
    n = sp.Integer(10) ** int(_scalar_of(digits))
    return _map(to_sym(x), lambda e: _round(e * n) / n)


def _fix(e):
    return sp.sign(e) * sp.floor(sp.Abs(e))


# ──────────────────────────────────────────────────────────────
#  Symbolic arrays: the shape and the arithmetic
# ──────────────────────────────────────────────────────────────

def _no_words(name: str, words, *known) -> None:
    for word in words:
        if isinstance(word, str) and word.lower() not in known:
            raise MatlabError(f"{name}: '{word}' does not work with symbols in "
                              "Evans.")


def _side(name: str, dim) -> int | None:
    """The dimension asked for, 1 or 2."""
    if dim is None:
        return None
    _no_words(name, [dim])
    if isinstance(dim, Sym) or np.size(dim) != 1 \
            or float(_scalar_of(dim)) not in (1.0, 2.0):
        raise MatlabError(f"{name}: with symbols, the dimension is 1 or 2.")
    return int(_scalar_of(dim))


def _toeplitz(rt, c, r=None):
    col = list(to_sym(c).matrix().T)
    if r is None:            # the row given, its conjugate down the side
        row, col = col, [col[0], *map(sp.conjugate, col[1:])]
    else:
        _no_words("toeplitz", [r])
        row = list(to_sym(r).matrix().T)
    return Sym(sp.ImmutableMatrix(len(col), len(row), lambda i, j: (
        col[i - j] if i >= j else row[j - i])))


def _hankel(rt, c, r=None):
    _no_words("hankel", [r])
    col = list(to_sym(c).matrix().T)
    row = [sp.S.Zero] * len(col) if r is None else list(to_sym(r).matrix().T)
    line = col + row[1:]
    return Sym(sp.ImmutableMatrix(len(col), len(row),
                                  lambda i, j: line[i + j]))


def _moves(name: str):
    """A command that only moves entries or puts zeros between them: it runs on
    the entries' numbers, and the symbols follow."""
    def moved(rt, x, *args):
        if any(isinstance(a, Sym) for a in args):
            raise MatlabError(f"{name}: with symbols, only the first input can "
                              "be symbolic.")
        m = to_sym(x).matrix()
        at = np.arange(1.0, m.rows * m.cols + 1).reshape(m.rows, m.cols)
        at = float(at[0, 0]) if at.size == 1 else at[0] if m.rows == 1 else at
        out = np.asarray(getattr(rt.lib, f"f_{name}")(at, *args))
        if out.ndim > 2:
            raise MatlabError(_s._NO_ND)
        return Sym(sp.ImmutableMatrix([
            [m[int(k) - 1] if k else sp.S.Zero for k in row]
            for row in np.atleast_2d(out)]))
    moved.__name__ = name
    return moved


def _lines(name: str, x, dim):
    """The columns of ``x``, or its rows for a row vector or ``dim`` 2, and
    whether they are rows."""
    m = to_sym(x).matrix()
    side = _side(name, dim)
    rows = side == 2 if side else m.rows == 1
    return ([list(m.row(i)) for i in range(m.rows)] if rows else
            [list(m.col(j)) for j in range(m.cols)]), rows


def _from_lines(lines, rows: bool) -> Sym:
    m = sp.Matrix(lines)
    return Sym(sp.ImmutableMatrix(m if rows else m.T))


def _running(name: str, join):
    def run(rt, x, dim=None, *more):
        if more:
            raise MatlabError(f"{name}: with symbols, Evans takes the array and "
                              "a dimension.")
        lines, rows = _lines(name, x, dim)
        return _from_lines([list(itertools.accumulate(line, join))
                            for line in lines], rows)
    return run


def mean(rt, x, dim=None):
    if isinstance(dim, str) and dim.lower() == "all":
        entries = list(to_sym(x).matrix())
        return Sym(sp.Add(*entries) / len(entries))
    lines, rows = _lines("mean", x, dim)
    return _from_lines([[sp.Add(*line) / len(line)] for line in lines], rows)


def trapz(rt, x, y=None, *more):
    _no_words("trapz", [y])
    if more:
        raise MatlabError("trapz: with symbols, Evans takes trapz(y) and "
                          "trapz(x, y).")
    given = x if y is None else y
    lines, rows = _lines("trapz", given, None)
    at = list(range(len(lines[0]))) if y is None else list(to_sym(x).matrix())
    if len(at) != len(lines[0]):
        raise MatlabError("trapz: x and y must have the same length.")
    return _from_lines([[sp.Add(*(
        (at[k + 1] - at[k]) * (line[k] + line[k + 1]) / 2
        for k in range(len(line) - 1)))] for line in lines], rows)


def polyval(rt, p, x):
    if 1 not in to_sym(p).matrix().shape:
        raise MatlabError("polyval: the first input must be a vector of "
                          "coefficients.")
    coefficients = list(to_sym(p).matrix())
    return _map(to_sym(x), lambda e: sp.expand(functools.reduce(
        lambda total, c: total * e + c, coefficients, sp.S.Zero)))


def kron(rt, a, b):
    return Sym(sp.ImmutableMatrix(sp.kronecker_product(
        sp.Matrix(to_sym(a).matrix()), sp.Matrix(to_sym(b).matrix()))))


def blkdiag(rt, *blocks):
    return Sym(sp.ImmutableMatrix(sp.diag(
        *(sp.Matrix(to_sym(b).matrix()) for b in blocks))))


def _pattern(test):
    """A question about where the zeros are, or which entries are the same."""
    def ask(rt, x, *more):
        if more:
            raise MatlabError("With symbols, Evans takes only the matrix here.")
        m = to_sym(x).matrix()
        return all(sp.simplify(e) == 0 for e in test(m))
    return ask


def _outside(m, keep):
    return [m[i, j] for i in range(m.rows) for j in range(m.cols)
            if not keep(i, j)]


def _differences(other):
    def pairs(m):
        return [sp.S.One] if m.rows != m.cols else list(m - other(m))
    return pairs


def _on_numbers(name: str):
    """A command that answers with plain numbers: for symbolic numbers only."""
    def answer(rt, x, *args, nargout=1):
        m = to_sym(x).matrix()
        said = {sp.true: 1, sp.false: 0}            # a comparison's answer
        entries = [said.get(e, e) for e in m]
        if not all(getattr(e, "is_number", True) for e in entries):
            raise MatlabError(f"{name}: Evans cannot tell which of these "
                              "symbolic values are zero. Put in numbers first, "
                              "with subs.")
        values = np.array([complex(e) for e in entries]).reshape(m.shape)
        values = values if values.imag.any() else values.real
        values = values.item() if values.size == 1 else (
            values[0] if m.rows == 1 else values)
        return getattr(rt.lib, f"f_{name}")(
            values, *args, **({"nargout": nargout} if nargout > 1 else {}))
    return answer


def _not_yet(name: str):
    def refuse(rt, *_, **__):
        raise MatlabError(f"{name} of a symbolic value isn't supported in Evans "
                          "yet; use double() first.")
    return refuse


def _ordered(name: str, entries) -> None:
    if not all(e.is_number and e.is_extended_real for e in entries):
        raise MatlabError(f"{name}: Evans cannot tell which of these symbolic "
                          "values is larger. Put in numbers first, with subs.")


def _extreme(name: str, better):
    def pick(rt, x, other=None, dim=None, *more, nargout=1):
        _no_words(name, [other, dim, *more])
        if more:
            raise MatlabError(f"{name}: with symbols, Evans takes the array and "
                              "a dimension.")
        if other is not None and (isinstance(other, Sym) or np.size(other)):
            if dim is not None:
                raise MatlabError(f"{name}: with two arrays there is no "
                                  "dimension.")
            if nargout > 1:
                raise MatlabError(f"{name}: with two arrays there is one output.")
            a, b = to_sym(x).matrix(), to_sym(other).matrix()
            _ordered(name, [*a, *b])
            if a.shape != b.shape and 1 not in (len(a), len(b)):
                raise MatlabError(f"{name}: the arrays must be the same size.")
            size = a.shape if len(a) >= len(b) else b.shape
            return Sym(sp.ImmutableMatrix(*size, lambda i, j: better(
                a[i, j] if len(a) > 1 else a[0], b[i, j] if len(b) > 1 else b[0])))
        lines, rows = _lines(name, x, dim)
        found, where = [], []
        for line in lines:
            _ordered(name, line)
            best = functools.reduce(better, line)
            found.append([best])
            where.append([line.index(best) + 1])
        out = _from_lines(found, rows)
        if nargout < 2:
            return out
        index = np.array(where, float)
        return out, float(index[0, 0]) if index.size == 1 else (
            index if rows else index.reshape(-1))
    return pick


def sort(rt, x, *options, nargout=1):
    _no_words("sort", options, "ascend", "descend")
    down = any(str(o).lower() == "descend" for o in options)
    dims = [o for o in options if not isinstance(o, str)]
    lines, rows = _lines("sort", x, dims[0] if dims else None)
    order = []
    for line in lines:
        _ordered("sort", line)
        keys = sorted(range(len(line)), key=functools.cmp_to_key(
            lambda i, j, v=line: 0 if v[i] == v[j] else
            (1 if v[i] > v[j] else -1) * (-1 if down else 1)))
        order.append(keys)
    out = _from_lines([[line[k] for k in keys]
                       for line, keys in zip(lines, order, strict=True)], rows)
    if nargout < 2:
        return out
    index = np.array(order, float) + 1
    index = index if rows else index.T
    return out, index[0] if index.shape[0] == 1 else index


def _reduce(name: str, start, join):
    """``sum`` or ``prod`` of a symbolic array, along a dimension."""
    def total(rt, x, dim=None):
        x = to_sym(x)
        m = x.matrix()
        if isinstance(dim, str) and dim.lower() == "all":
            return Sym(functools.reduce(join, m, start))
        side = _side(name, dim)
        axis = side - 1 if side else 1 if m.rows == 1 else 0
        if axis == 0:
            return Sym(sp.ImmutableMatrix([[functools.reduce(
                join, m[:, j], start) for j in range(m.cols)]]))
        if axis == 1:
            return Sym(sp.ImmutableMatrix([[functools.reduce(
                join, m[i, :], start)] for i in range(m.rows)]))
    total.__name__ = name
    return total


def null(rt, A, *_):
    basis = to_sym(A).matrix().nullspace()
    m = to_sym(A).matrix()
    return Sym(sp.ImmutableMatrix(sp.Matrix.hstack(*basis))) if basis \
        else Sym(sp.ImmutableMatrix(m.cols, 0, []))


def rref(rt, A, *_, nargout=1):
    reduced, pivots = to_sym(A).matrix().rref()
    return (Sym(reduced), np.array([p + 1.0 for p in pivots])) \
        if nargout >= 2 else Sym(reduced)


def dot(rt, a, b, dim=None):
    if dim is not None:
        raise MatlabError("dot: Evans takes no dimension for symbolic "
                          "vectors.")
    x, y = to_sym(a).matrix(), to_sym(b).matrix()
    if 1 not in x.shape or 1 not in y.shape:
        raise MatlabError("dot: with symbols, Evans takes two vectors.")
    x, y = list(x), list(y)
    if len(x) != len(y):
        raise MatlabError("A and B must be same size.")
    return Sym(sum((sp.conjugate(p) * q for p, q in zip(x, y, strict=True)),
                   sp.Integer(0)))


def cross(rt, a, b, *_):
    A, B = to_sym(a).matrix(), to_sym(b).matrix()
    if len(A) != 3 or len(B) != 3:
        raise MatlabError("A and B must be vectors of 3 elements.")
    out = sp.Matrix(list(A)).cross(sp.Matrix(list(B)))
    return Sym(out.T if A.rows == 1 else out)


def norm(rt, x, p=2):
    m = to_sym(x).matrix()
    kind = _as_text(p).lower() if isinstance(p, str) else to_double(p)
    if 1 in m.shape or kind == "fro":
        if kind in (2, "fro"):
            return Sym(sp.sqrt(sum(sp.Abs(e) ** 2 for e in m)))
        if kind == 1:
            return Sym(sum(sp.Abs(e) for e in m))
        if kind in ("inf", np.inf):
            return Sym(sp.Max(*(sp.Abs(e) for e in m)))
    raise MatlabError("norm: Evans has the vector norms and 'fro' for "
                      "symbolic input.")


# ──────────────────────────────────────────────────────────────
#  Assumptions
# ──────────────────────────────────────────────────────────────

def _table(rt) -> dict:
    """name → the conditions assumed of it (words and inequalities)."""
    found = getattr(rt, "assumed", None)
    if found is None:
        found = rt.assumed = {}
    return found


def _conditions(cond) -> list:
    if isinstance(cond, sp.And):
        return [c for a in cond.args for c in _conditions(a)]
    return [cond]


def assume(rt, cond, kind=None, *, more: bool = False):
    """``assume(x > 0)``, ``assume(x, 'real')``, ``assume(x, 'clear')``."""
    table = _table(rt)
    if kind is not None:
        words = [_as_text(kind).lower()] if isinstance(kind, str) else [
            _as_text(k).lower() for k in kind]
        for v in _s._items(cond):
            name = str(_as_var(v))
            if words == ["clear"]:
                table.pop(name, None)
                continue
            for w in words:
                if w not in _s._ASSUMPTIONS:
                    raise MatlabError(f"Unknown assumption '{w}'. Use real, "
                                      f"positive, integer or rational.")
            table[name] = (table.get(name, []) if more else []) + words
        return
    fresh: dict = {}
    for c in to_sym(cond).matrix():
        for one in _conditions(c):
            names = [s for s in one.free_symbols]
            if len(names) != 1 or not isinstance(
                    one, sp.core.relational.Relational):
                raise MatlabError("assume: Evans takes conditions on one "
                                  "variable each, such as x > 0.")
            fresh.setdefault(names[0].name, []).append(one)
    for name, conds in fresh.items():
        table[name] = (table.get(name, []) if more else []) + conds


def assume_also(rt, cond, kind=None):
    assume(rt, cond, kind, more=True)


def assumptions(rt, x=None):
    """The conditions assumed, as a row of them."""
    wanted = None if x is None else {s.name for s in to_sym(x).free()}
    out = []
    for name, conds in _table(rt).items():
        if wanted is None or name in wanted:
            for c in conds:
                out.append(sp.Symbol(f"in({name}, '{c}')")
                           if isinstance(c, str) else c)
    return Sym(sp.ImmutableMatrix([out])) if out else np.zeros((0, 0))


def _stand_in(symbol, conds) -> sp.Symbol:
    """The SymPy symbol that has the assumptions a table entry says."""
    known: dict = {k: True for k, v in symbol.assumptions0.items()
                   if v and k in ("real", "positive", "integer", "rational")}
    for c in conds:
        if isinstance(c, str):
            known[c] = True
            continue
        c = c if c.lhs == symbol else c.reversed
        if c.lhs != symbol or not c.rhs.is_real:
            continue
        known.setdefault("real", True)
        if isinstance(c, sp.StrictGreaterThan) and c.rhs >= 0 or (
                isinstance(c, sp.GreaterThan) and c.rhs > 0):
            known["positive"] = True
        elif isinstance(c, sp.GreaterThan) and c.rhs == 0:
            known["nonnegative"] = True
        elif isinstance(c, sp.StrictLessThan) and c.rhs <= 0 or (
                isinstance(c, sp.LessThan) and c.rhs < 0):
            known["negative"] = True
        elif isinstance(c, sp.LessThan) and c.rhs == 0:
            known["nonpositive"] = True
        elif isinstance(c, sp.Unequality) and c.rhs == 0:
            known["zero"] = False
    return sp.Symbol(symbol.name, **known)


def _replace(value, table):
    """``value`` with symbols swapped, inside cells, structs and tuples."""
    if isinstance(value, Sym):
        return Sym(value.expr.xreplace(table)) if not value.is_matrix else \
            Sym(value.expr.applyfunc(lambda e: e.xreplace(table)))
    if isinstance(value, Struct):
        return Struct({k: _replace(v, table) for k, v in value.items()})
    if isinstance(value, tuple):
        return tuple(_replace(v, table) for v in value)
    return value


#: Functions whose answer depends on what is assumed.
ASSUMING = frozenset("""simplify int solve limit isAlways rewrite combine
    expand symsum fourier ifourier laplace ilaplace""".split())


def assuming(name: str, fn):
    """``fn`` run with the assumptions made with ``assume``."""
    @functools.wraps(fn)
    def run(rt, *args, **kwargs):
        table = _table(rt)
        if not table:
            return fn(rt, *args, **kwargs)
        there = {}
        for a in args:
            if isinstance(a, Sym):
                for s in a.free():
                    if s.name in table:
                        there[s] = _stand_in(s, table[s.name])
        back = {new: old for old, new in there.items()}
        out = fn(rt, *(_replace(a, there) for a in args), **kwargs)
        out = _replace(out, back)
        if name == "solve" and isinstance(out, Sym):
            out = _allowed(out, args, table)
        return out
    return run


def _allowed(found: Sym, args, table) -> Sym:
    """The solutions the assumed inequalities do not rule out."""
    names = {s.name for a in args if isinstance(a, Sym) for s in a.free()
             if s.name in table}
    if len(names) != 1:
        return found
    conds = [c for c in table[names.pop()] if not isinstance(c, str)]

    def fine(v) -> bool:
        if not v.is_number:
            return True
        for c in conds:
            s = next(iter(c.free_symbols))
            try:
                if c.subs(s, v) == sp.false:
                    return False
            except TypeError:                      # a complex solution
                return False
        return True
    keep = [v for v in found.matrix() if fine(v)]
    return _columns_of(keep)


# ──────────────────────────────────────────────────────────────
#  Showing
# ──────────────────────────────────────────────────────────────

def display_formula(rt, formula, *_):
    """``displayFormula('y == x^2')``: the formula, written as given."""
    if isinstance(formula, Sym):
        print(formula)
        return
    for line in ([formula] if isinstance(formula, str) else formula):
        print(_as_text(line))


def sympref(rt, *args):
    """Accepted for compatibility: formulas always print one way."""
    return Struct()


NEW = {
    "jacobian": jacobian, "hessian": hessian, "laplacian": laplacian,
    "divergence": divergence, "curl": curl,
    "symsum": symsum, "symprod": symprod, "coeffs": coeffs,
    "charpoly": charpoly, "equationsToMatrix": equations_to_matrix,
    "vpasolve": vpasolve, "lhs": side("lhs"), "rhs": side("rhs"),
    "children": children, "rewrite": rewrite, "combine": combine,
    "piecewise": piecewise, "rectangularPulse": rectangular_pulse,
    "triangularPulse": triangular_pulse,
    "fourier": fourier, "ifourier": ifourier,
    "assume": assume, "assumeAlso": assume_also, "assumptions": assumptions,
    "displayFormula": display_formula, "sympref": sympref,
}

OVERLOADS = {
    "gradient": gradient, "eig": eig, "round": round_,
    **{name: _moves(name) for name in (
        "diag", "triu", "tril", "reshape", "fliplr", "flipud", "flip", "rot90",
        "circshift", "repmat", "permute", "ipermute",
        "fftshift", "ifftshift")},
    **{name: _on_numbers(name) for name in ("find", "logical", "any", "all")},
    **{name: _not_yet(name) for name in (
        "bounds", "compan", "cumtrapz", "median", "range", "sortrows",
        "meshgrid", "nanmean", "nansum")},
    "isdiag": _pattern(lambda m: _outside(m, lambda i, j: i == j)),
    "istriu": _pattern(lambda m: _outside(m, lambda i, j: i <= j)),
    "istril": _pattern(lambda m: _outside(m, lambda i, j: i >= j)),
    "issymmetric": _pattern(_differences(lambda m: m.T)),
    "ishermitian": _pattern(_differences(lambda m: m.H)),
    "toeplitz": _toeplitz, "hankel": _hankel,
    "cumsum": _running("cumsum", sp.Add), "cumprod": _running("cumprod", sp.Mul),
    "mean": mean, "trapz": trapz, "polyval": polyval, "kron": kron,
    "blkdiag": blkdiag, "sort": sort,
    "max": _extreme("max", lambda a, b: a if a >= b else b),
    "min": _extreme("min", lambda a, b: a if a <= b else b),
    "floor": lambda rt, x: _map(to_sym(x), sp.floor),
    "ceil": lambda rt, x: _map(to_sym(x), sp.ceiling),
    "fix": lambda rt, x: _map(to_sym(x), _fix),
    "factorial": lambda rt, x: _map(to_sym(x), sp.factorial),
    "gamma": lambda rt, x: _map(to_sym(x), sp.gamma),
    "erf": lambda rt, x: _map(to_sym(x), sp.erf),
    "erfc": lambda rt, x: _map(to_sym(x), sp.erfc),
    "sec": lambda rt, x: _map(to_sym(x), sp.sec),
    "csc": lambda rt, x: _map(to_sym(x), sp.csc),
    "cot": lambda rt, x: _map(to_sym(x), sp.cot),
    "asinh": lambda rt, x: _map(to_sym(x), sp.asinh),
    "acosh": lambda rt, x: _map(to_sym(x), sp.acosh),
    "atanh": lambda rt, x: _map(to_sym(x), sp.atanh),
    "atan2": lambda rt, y, x: Sym(_s._elementwise(
        sp.atan2, to_sym(y).expr, to_sym(x).expr)),
    "sum": _reduce("sum", sp.Integer(0), lambda a, b: a + b),
    "prod": _reduce("prod", sp.Integer(1), lambda a, b: a * b),
    "trace": lambda rt, A: Sym(_s._square(A).trace()),
    "rank": lambda rt, A: int(to_sym(A).matrix().rank()),
    "null": null, "rref": rref, "dot": dot, "cross": cross, "norm": norm,
    "expm": lambda rt, A: Sym(sp.simplify(_s._square(A).exp())),
}

COUNTS_OUTPUTS = {"coeffs", "equationsToMatrix", "vpasolve", "eig", "rref",
                  "max", "min", "sort", "find"}

__all__ = ["ASSUMING", "COUNTS_OUTPUTS", "NEW", "OVERLOADS",
           "assuming"]
