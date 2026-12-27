"""
Everyday small functions.
=========================
What scripts use without thinking about it: ``cellstr`` and ``strings``,
trigonometry in degrees, changes of coordinates, bits, Riccati and Lyapunov
equations, windows, outliers. Each is a few lines over NumPy, SciPy or a
function the library already has.

A mixin of :class:`.matlab_runtime._Library`, imported the way
:mod:`.lib_stats` explains.
"""

from __future__ import annotations

import calendar
import re

import control as ctl
import numpy as np

from ..numerics import own_units, to_ss
from .lib_maths import _flat, _int, _trim, _whole
from .lib_stats import _matrix, _out, _square
from .matlab_runtime import (
    Cell,
    CharMatrix,
    MatlabError,
    Missing,
    Str,
    StrArray,
    Struct,
    _as2d,
    _is_lti,
    _nargout,
    _numel,
    _scalar_of,
    _strarray,
)

_DEG = 180 / np.pi

KEYWORDS = frozenset(
    "break case catch classdef continue else elseif end for function global "
    "if otherwise parfor persistent return spmd switch try while".split())

#: Name → (function of the ratio, whether the ratio is inverted first). An
#: argument outside the real range gives a complex angle, as in MATLAB.
_INVERSES = {
    "acos": (np.emath.arccos, False), "asin": (np.emath.arcsin, False),
    "atan": (np.arctan, False), "acot": (np.arctan, True),
    "asec": (np.emath.arccos, True), "acsc": (np.emath.arcsin, True),
}


def _inverse(name: str, degrees: bool):
    fn, inverted = _INVERSES[name]

    def function(self, x):
        a = np.asarray(x)
        with np.errstate(divide="ignore", invalid="ignore"):
            return _out(fn(1 / a.astype(complex if a.dtype.kind == "c"
                                        else float)
                           if inverted else a) * (_DEG if degrees else 1))
    function.__doc__ = f"``{name}(x)``, in degrees for ``{name}d``."
    return function


def _reciprocal(name: str, of: str):
    def function(self, x):
        with np.errstate(divide="ignore", invalid="ignore"):
            return _out(1 / np.asarray(getattr(self, "f_" + of)(x)))
    function.__doc__ = f"``{name}(x)`` is ``1/{of}(x)``."
    return function


def _inverse_hyperbolic(name: str, fn):
    def function(self, x):
        with np.errstate(divide="ignore", invalid="ignore"):
            return _out(fn(1 / np.asarray(x, complex)))
    function.__doc__ = f"``{name}(x)``."
    return function


def _window(name: str, *defaults):
    """A window of :mod:`scipy.signal.windows`, as a column."""
    def function(self, n, *args):
        from scipy.signal import windows
        values = [float(_scalar_of(a)) for a in args] or list(defaults)
        n = _int(n, "The window length")
        w = np.ones(n) if n == 1 else getattr(windows, name)(n, *values)
        return _out(np.asarray(w).reshape(-1, 1))
    return function


def _real(name: str, fn, wrong):
    def function(self, *args):
        a = [np.asarray(x) for x in args]
        if any(x.dtype.kind == "c" for x in a) or np.any(wrong(*a)):
            raise MatlabError(f"{name} produced complex result.")
        with np.errstate(divide="ignore"):
            return _out(fn(*(x.astype(float) for x in a)))
    return function


def _texts(x) -> list[str]:
    if isinstance(x, CharMatrix):
        return [str(r) for r in x.rows]
    if isinstance(x, str):
        return [str(x)]
    if isinstance(x, Cell) and all(isinstance(v, str) for v in x):
        return [str(v) for v in x]
    raise MatlabError("The input must be text.")


def _abcd(sys, name: str) -> ctl.StateSpace:
    if not _is_lti(sys):
        raise MatlabError(f"{name} needs a model.")
    if isinstance(sys, ctl.StateSpace):
        return sys
    from .api import _realised
    return to_ss(_realised(sys))


def _lyapunov(solve, A, Q):
    """``solve(A, Q)`` with the states of about one size, where ``A`` spans
    many decades as a companion form at 1e-7 rad/s does."""
    from scipy.linalg import matrix_balance
    small, (size, _) = matrix_balance(A, permute=False, separate=True)
    if Q.shape != A.shape or size.max() < 1e3 * size.min():
        return solve(A, Q)
    units = np.outer(size, size)
    return solve(small, Q / units) * units


def _riccati(solver: str, A, B, Q, R, S, E):
    """``(X, K, L)`` of a Riccati equation, continuous or discrete."""
    import scipy.linalg as la
    A, B = _square(A, solver), _matrix(B)
    n, m = B.shape
    Q = _matrix(Q)
    R = np.eye(m) if R is None or not _numel(R) else _matrix(R)
    R = R * np.eye(m) if R.size == 1 else R
    S = np.zeros((n, m)) if S is None or not _numel(S) else _matrix(S)
    E = None if E is None or not _numel(E) else _matrix(E)
    solve = la.solve_continuous_are if solver == "care" \
        else la.solve_discrete_are
    try:
        X = solve(A, B, Q, R, e=E, s=S)
    except (np.linalg.LinAlgError, ValueError) as exc:
        raise MatlabError(f"{solver}: no stabilising solution was found "
                          f"({exc}).") from None
    M = np.eye(n) if E is None else E
    K = np.linalg.solve(R, B.T @ X @ M + S.T) if solver == "care" else \
        np.linalg.solve(R + B.T @ X @ B, B.T @ X @ A + S.T)
    L = la.eigvals(A - B @ K, E)
    return X, K, L[np.lexsort((L.imag, L.real))].reshape(-1, 1)


class CommonLibrary:
    """See the module's docstring."""

    # ── text ────────────────────────────────────────────────────

    def f_cellstr(self, x):
        """``cellstr(x)``: text as a cell array of char vectors, the rows of
        a char matrix without the blanks at their end."""
        if isinstance(x, np.ndarray) and not x.size:
            return Cell([""], rows=1)
        if getattr(x, "ml_class", "") == "categorical":
            x = self.f_string(x)
        texts = _texts(x)
        if isinstance(x, CharMatrix) or type(x) is str:
            texts = [t.rstrip() for t in texts]
        return Cell(texts, rows=x.rows if isinstance(x, Cell) else len(texts))

    def f_strings(self, *size):
        """``strings(m, n)``: an array of empty strings."""
        dims = [int(v) for a in size for v in np.asarray(a, float).reshape(-1)]
        m, n = (dims * 2 if len(dims) == 1 else dims or [1, 1])[:2]
        if m * n == 1:
            return Str("")
        out = StrArray([Str("")] * (m * n), rows=m)
        if not m * n:
            out.empty_dims = (m, n)
        return out

    def f_convertCharsToStrings(self, *args):
        out = tuple(
            _strarray(list(a), a.rows)
            if type(a) is Cell and len(a)
            and all(isinstance(v, str) for v in a)
            else Str("\n".join(a.rows)) if isinstance(a, CharMatrix)
            else Str(a) if type(a) is str else a for a in args)
        return out[0] if len(out) == 1 else out

    def f_convertStringsToChars(self, *args):
        out = tuple(
            Cell([str(v) for v in a], rows=a.rows)
            if isinstance(a, StrArray)
            else str(a) if isinstance(a, Str) and not isinstance(a, Missing)
            else a for a in args)
        return out[0] if len(out) == 1 else out

    def f_convertContainedStringsToChars(self, *args):
        def inside(a):
            if isinstance(a, Cell) and not isinstance(a, StrArray):
                return Cell([inside(v) for v in a], rows=a.rows)
            if isinstance(a, Struct):
                return Struct({k: inside(v) for k, v in a.items()})
            return self.f_convertStringsToChars(a)
        out = tuple(inside(a) for a in args)
        return out[0] if len(out) == 1 else out

    def f_isStringScalar(self, x):
        return isinstance(x, Str)

    def f_iskeyword(self, name):
        return str(name) in KEYWORDS

    def f_strjust(self, s, side="right"):
        """``strjust(s, 'left')``: blanks moved to the other end."""
        def row(t):
            body = t.strip(" ")
            low = str(side).lower()
            return body.ljust(len(t)) if low == "left" else \
                body.rjust(len(t)) if low == "right" else \
                (" " * ((len(t) - len(body)) // 2) + body).ljust(len(t))
        if isinstance(s, CharMatrix):
            return CharMatrix([row(r) for r in s.rows])
        return row(str(s))

    def f_regexptranslate(self, how, text):
        """``regexptranslate('escape', s)`` or ``'wildcard'``."""
        low, text = str(how).lower(), str(text)
        if low == "escape":
            return re.sub(r"([\\^$.|?*+()\[\]{}])", r"\\\1", text)
        if low == "wildcard":
            return text.replace(".", r"\.").replace("*", ".*") \
                .replace("?", ".")
        raise MatlabError("regexptranslate: the first input must be "
                          "'escape' or 'wildcard'.")

    # ── numbers ─────────────────────────────────────────────────

    def f_atan2d(self, y, x):
        return _out(np.arctan2(np.asarray(y, float),
                               np.asarray(x, float)) * _DEG)

    def f_sinpi(self, x):
        """``sinpi(x)`` is ``sin(pi*x)``, exact at whole and half numbers."""
        return self.f_sind(np.asarray(x) * 180.0)

    def f_cospi(self, x):
        return self.f_cosd(np.asarray(x) * 180.0)

    f_realsqrt = _real("realsqrt", np.sqrt, lambda x: x < 0)
    f_reallog = _real("reallog", np.log, lambda x: x < 0)
    f_realpow = _real("realpow", np.power,
                      lambda x, y: (x < 0) & (y != np.round(y)))

    def f_pow2(self, a, e=None):
        """``pow2(e)`` is ``2.^e``; ``pow2(a, e)`` is ``a.*2.^e``."""
        if e is None:
            return _out(2.0 ** np.asarray(a))
        return _out(np.asarray(a) * 2.0 ** np.fix(np.asarray(e, float)))

    def f_erfcx(self, x):
        from scipy.special import erfcx
        return _out(erfcx(np.asarray(x, float)))

    def f_bitget(self, a, bit):
        """``bitget(a, n)``: bit ``n``, the lowest being 1."""
        return _out((np.asarray(a, dtype=np.int64)
                     >> (np.asarray(bit, dtype=np.int64) - 1)) & 1) * 1.0

    def f_bitset(self, a, bit, value=1):
        n = np.int64(1) << (np.asarray(bit, dtype=np.int64) - 1)
        whole = np.asarray(a, dtype=np.int64)
        return _out(np.where(np.asarray(value, float) != 0,
                             whole | n, whole & ~n)) * 1.0

    # ── coordinates ─────────────────────────────────────────────

    @_nargout
    def f_cart2pol(self, x, y, z=None, nargout=1):
        """``[theta, rho] = cart2pol(x, y)``, and ``z`` unchanged."""
        x, y = np.asarray(x, float), np.asarray(y, float)
        out = (_out(np.arctan2(y, x)), _out(np.hypot(x, y)), z)
        return out[0] if nargout <= 1 else out[:2 if z is None else 3]

    @_nargout
    def f_pol2cart(self, theta, rho, z=None, nargout=1):
        t, r = np.asarray(theta, float), np.asarray(rho, float)
        out = (_out(r * np.cos(t)), _out(r * np.sin(t)), z)
        return out[0] if nargout <= 1 else out[:2 if z is None else 3]

    @_nargout
    def f_cart2sph(self, x, y, z, nargout=1):
        """``[azimuth, elevation, r] = cart2sph(x, y, z)``."""
        x, y, z = (np.asarray(v, float) for v in (x, y, z))
        flat = np.hypot(x, y)
        out = (_out(np.arctan2(y, x)), _out(np.arctan2(z, flat)),
               _out(np.hypot(flat, z)))
        return out[0] if nargout <= 1 else out

    @_nargout
    def f_sph2cart(self, azimuth, elevation, r, nargout=1):
        a, e, r = (np.asarray(v, float) for v in (azimuth, elevation, r))
        out = (_out(r * np.cos(e) * np.cos(a)),
               _out(r * np.cos(e) * np.sin(a)), _out(r * np.sin(e)))
        return out[0] if nargout <= 1 else out

    # ── matrices ────────────────────────────────────────────────

    def f_istril(self, A):
        a = _as2d(np.asarray(A))
        return bool(np.array_equal(a, np.tril(a)))

    def f_istriu(self, A):
        a = _as2d(np.asarray(A))
        return bool(np.array_equal(a, np.triu(a)))

    def f_rcond(self, A):
        """The reciprocal condition number in the 1-norm; 0 for a singular
        matrix."""
        a = _square(A, "rcond")
        try:
            inverse = np.linalg.inv(a)
        except np.linalg.LinAlgError:
            return 0.0
        return float(1 / (np.linalg.norm(a, 1) * np.linalg.norm(inverse, 1)))

    def f_condest(self, A):
        r = self.f_rcond(self.f_full(A))
        return 1 / r if r else float("inf")

    def f_polyvalm(self, p, X):
        """A polynomial of a square matrix."""
        x = _square(X, "polyvalm")
        out = np.zeros_like(x)
        for c in np.asarray(p).reshape(-1):
            out = out @ x + c * np.eye(len(x))
        return _out(out)

    @_nargout
    def f_planerot(self, x, nargout=1):
        """``[G, y] = planerot(x)``: the rotation that makes ``x(2)`` 0."""
        a, b = np.asarray(x, float).reshape(-1)
        r = np.hypot(a, b)
        G = np.eye(2) if b == 0 else np.array([[a, b], [-b, a]]) / r
        return (G, _out((G @ [a, b]).reshape(-1, 1)))[:max(nargout, 1)] \
            if nargout > 1 else G

    def f_subspace(self, A, B):
        """The largest angle between two subspaces."""
        from scipy.linalg import subspace_angles
        return float(subspace_angles(_matrix(A), _matrix(B)).max())

    def f_padarray(self, A, size, value=0.0, where="both"):
        """``padarray(A, [r c], value, 'pre'|'post'|'both')``; the value may
        be ``'replicate'``, ``'symmetric'`` or ``'circular'``."""
        a = _whole(A)
        if isinstance(value, str) and value.lower() in ("pre", "post", "both"):
            value, where = 0.0, value
        n = [int(v) for v in np.asarray(size, float).reshape(-1)]
        while a.ndim < len(n):
            a = a[..., None]
        n += [0] * (a.ndim - len(n))
        low = str(where).lower()
        pads = [(k if low != "post" else 0, k if low != "pre" else 0)
                for k in n]
        if isinstance(value, str):
            mode = {"replicate": "edge", "symmetric": "symmetric",
                    "circular": "wrap"}.get(value.lower())
            if mode is None:
                raise MatlabError(f"padarray: unknown method '{value}'.")
            return _trim(np.pad(a, pads, mode=mode))
        return _trim(np.pad(a, pads, constant_values=_scalar_of(value)))

    def f_symmatrix2sym(self, x):
        """A symbolic matrix element by element, which it already is here."""
        return x

    def f_ipermute(self, A, order):
        """Undoes ``permute(A, order)``."""
        order = np.asarray(order, float).reshape(-1)
        return self.f_permute(A, np.argsort(order) + 1.0)

    @_nargout
    def f_topkrows(self, X, k, cols=None, *more, nargout=1):
        """The first ``k`` rows of ``sortrows`` in descending order."""
        if cols is None:
            cols = 1.0
            if not hasattr(X, "columns"):
                cols = -np.arange(1.0, _as2d(np.asarray(X)).shape[1] + 1)
                rows, order = self.f_sortrows(X, cols, nargout=2)
                k = min(_int(k, "K"), _as2d(rows).shape[0])
                return (_out(_as2d(rows)[:k]), _out(np.asarray(order)
                        .reshape(-1, 1)[:k]))[:nargout] if nargout > 1 \
                    else _out(_as2d(rows)[:k])
        return self.f_head(self.f_sortrows(X, cols, *(more or ("descend",))),
                           _int(k, "K"))

    # ── integration and equations ───────────────────────────────

    def f_quad(self, f, a, b, *_):
        return self.f_integral(f, a, b)

    def f_quadl(self, f, a, b, *_):
        return self.f_integral(f, a, b)

    def f_quad2d(self, f, a, b, c, d, *_):
        return self.f_integral2(f, a, b, c, d)

    def f_triplequad(self, f, a, b, c, d, e, g, *_):
        return self.f_integral3(f, a, b, c, d, e, g)

    def f_optimget(self, options, name, default=None):
        """One option, or ``default`` when it is not set."""
        want = str(name).lower()
        for key, value in dict(options or {}).items():
            if str(key).lower() == want and (
                    isinstance(value, str) or _numel(value)):
                return value
        return np.zeros((0, 0)) if default is None else default

    @_nargout
    def f_ode23t(self, *args, nargout=1):
        return self.f_ode23s(*args, nargout=nargout)

    @_nargout
    def f_ode23tb(self, *args, nargout=1):
        return self.f_ode23s(*args, nargout=nargout)

    # ── control ─────────────────────────────────────────────────

    def f_lyap(self, A, Q, C=None):
        """``lyap(A, Q)``: ``A*X + X*A' + Q = 0``; ``lyap(A, B, C)``:
        ``A*X + X*B + C = 0``."""
        from scipy import linalg as la
        if C is None:
            return _out(_lyapunov(la.solve_continuous_lyapunov,
                                  _square(A, "lyap"), -_matrix(Q)))
        return _out(la.solve_sylvester(_square(A, "lyap"),
                                       _square(Q, "lyap"), -_matrix(C)))

    def f_dlyap(self, A, Q):
        """``dlyap(A, Q)``: ``A*X*A' - X + Q = 0``."""
        from scipy.linalg import solve_discrete_lyapunov
        return _out(_lyapunov(solve_discrete_lyapunov, _square(A, "dlyap"),
                              _matrix(Q)))

    @_nargout
    def f_care(self, A, B, Q, R=None, S=None, E=None, nargout=1):
        """``[X, L, G] = care(A, B, Q, R, S, E)``."""
        X, K, L = _riccati("care", A, B, Q, R, S, E)
        return (_out(X), _out(L), _out(K))[:nargout] if nargout > 1 \
            else _out(X)

    @_nargout
    def f_dare(self, A, B, Q, R=None, S=None, E=None, nargout=1):
        X, K, L = _riccati("dare", A, B, Q, R, S, E)
        return (_out(X), _out(L), _out(K))[:nargout] if nargout > 1 \
            else _out(X)

    @_nargout
    def f_icare(self, A, B, Q, R=None, S=None, E=None, G=None, nargout=1):
        """``[X, K, L] = icare(A, B, Q, R, S, E)``."""
        if G is not None and np.any(np.asarray(G)):
            raise MatlabError("icare: the G term is not in Evans.")
        X, K, L = _riccati("care", A, B, Q, R, S, E)
        return (_out(X), _out(K), _out(L))[:nargout] if nargout > 1 \
            else _out(X)

    @_nargout
    def f_idare(self, A, B, Q, R=None, S=None, E=None, nargout=1):
        X, K, L = _riccati("dare", A, B, Q, R, S, E)
        return (_out(X), _out(K), _out(L))[:nargout] if nargout > 1 \
            else _out(X)

    @_nargout
    def f_dlqr(self, A, B, Q, R=None, N=None, nargout=1):
        """``[K, S, e] = dlqr(A, B, Q, R, N)``: the gain that minimises the
        sum of ``x'Qx + u'Ru + 2x'Nu``."""
        X, K, L = _riccati("dare", A, B, Q, R, N, None)
        return (_out(K), _out(X), _out(L))[:nargout] if nargout > 1 \
            else _out(K)

    @_nargout
    def f_balreal(self, sys, nargout=1):
        """``[sysb, g] = balreal(sys)``: a stable model with equal, diagonal
        Gramians, whose entries are ``g``."""
        import scipy.linalg as la
        full = _abcd(sys, "balreal")
        s, pace, gain, size = own_units(full)
        poles = np.linalg.eigvals(s.A)
        inside = np.abs(poles) < 1 if s.dt else poles.real < 0
        if not np.all(inside):
            raise MatlabError("balreal: Evans balances stable models only.")
        solve = (lambda a, q: la.solve_discrete_lyapunov(a, q)) if s.dt \
            else (lambda a, q: la.solve_continuous_lyapunov(a, -q))
        Wc, Wo = solve(s.A, s.B @ s.B.T), solve(s.A.T, s.C.T @ s.C)
        try:
            R = np.linalg.cholesky((Wc + Wc.T) / 2)
        except np.linalg.LinAlgError:
            raise MatlabError("balreal: the model has states that cannot be "
                              "controlled; use minreal first.") from None
        lam, U = np.linalg.eigh(R.T @ Wo @ R)
        lam, U = lam[::-1], U[:, ::-1]
        if lam[-1] <= 1e-14 * lam[0]:
            raise MatlabError("balreal: the model has states that cannot be "
                              "observed; use minreal first.")
        g = np.sqrt(lam)
        Ti = R @ U / np.sqrt(g)                       # x = Ti*z
        T = np.linalg.inv(Ti)
        level = np.sqrt(gain * pace)                  # back from own units
        out = ctl.ss(pace * T @ s.A @ Ti, level * T @ s.B, level * s.C @ Ti,
                     full.D, s.dt)
        g = gain * g
        T = T / size * np.sqrt(gain / pace)
        Ti = Ti * size[:, None] * np.sqrt(pace / gain)
        return (out, _out(g.reshape(-1, 1)), _out(T), _out(Ti))[:nargout] \
            if nargout > 1 else out

    def f_ss2ss(self, sys, T):
        """The same model in the states ``z = T*x``."""
        s, T = _abcd(sys, "ss2ss"), _square(T, "ss2ss")
        Ti = np.linalg.inv(T)
        return ctl.ss(T @ s.A @ Ti, T @ s.B, s.C @ Ti, s.D, s.dt)

    @_nargout
    def f_getPeakGain(self, sys, *_, nargout=1):
        """``[gpeak, fpeak] = getPeakGain(sys)``: the largest gain over all
        frequencies, and where it is."""
        gain = float(self.f_norm(sys, np.inf))
        if nargout < 2:
            return gain
        w = np.concatenate([[0.0], np.logspace(-6, 6, 4000)])
        if sys.dt:
            w = np.linspace(0, np.pi / (1 if sys.dt is True else sys.dt),
                            4001)
        s, pace, *_ = own_units(_abcd(sys, "getPeakGain"))
        top = [np.linalg.norm(np.atleast_2d(s(np.exp(1j * v * float(sys.dt))
                                              if sys.dt else 1j * v)), 2)
               for v in w]
        return gain, float(w[int(np.argmax(top))]) * pace

    f_hinfnorm = f_getPeakGain

    def f_order(self, sys):
        """The number of states."""
        return float(_abcd(sys, "order").nstates)

    def f_issiso(self, sys):
        return bool(sys.ninputs == sys.noutputs == 1)

    def f_isct(self, sys):
        return not sys.dt

    def f_isdt(self, sys):
        return bool(sys.dt)

    def f_isproper(self, sys):
        """Whether no numerator has a higher degree than its denominator."""
        if isinstance(sys, ctl.StateSpace):
            return True
        return all(len(np.trim_zeros(n, "f")) <= len(np.trim_zeros(d, "f"))
                   for r, q in zip(sys.num, sys.den, strict=True)
                   for n, d in zip(r, q, strict=True))

    # ── statistics and signals ──────────────────────────────────

    def f_geomean(self, x):
        a = np.asarray(x, float)
        with np.errstate(divide="ignore"):
            return _out(np.exp(_down(a, lambda c: np.mean(np.log(c), 0))))

    def f_harmmean(self, x):
        with np.errstate(divide="ignore"):
            return _out(_down(np.asarray(x, float),
                              lambda c: 1 / np.mean(1 / c, 0)))

    def f_moment(self, x, k):
        """The central moment of order ``k``."""
        n = _int(k, "The order")
        return _out(_down(np.asarray(x, float),
                          lambda c: np.mean((c - c.mean(0)) ** n, 0)))

    @_nargout
    def f_corr(self, X, Y=None, *options, nargout=1):
        """Pearson's correlation of the columns of ``X`` (with those of
        ``Y``), and its p-value."""
        from scipy import stats
        if isinstance(Y, str) or options:
            raise MatlabError("corr: options are not in Evans; it gives "
                              "Pearson's correlation.")
        x = _matrix(X)
        y = x if Y is None else _matrix(Y)
        if len(x) != len(y):
            raise MatlabError("X and Y must have the same number of rows.")
        n = len(x)
        xc, yc = x - x.mean(0), y - y.mean(0)
        with np.errstate(divide="ignore", invalid="ignore"):
            r = np.clip(xc.T @ yc / np.outer(np.linalg.norm(xc, axis=0),
                                             np.linalg.norm(yc, axis=0)),
                        -1, 1)
            t = r * np.sqrt((n - 2) / (1 - r ** 2))
        p = 2 * stats.t.sf(np.abs(t), n - 2)
        if Y is None:                       # a column against itself
            np.fill_diagonal(r, 1.0)
            np.fill_diagonal(p, 1.0)
        return (_out(r), _out(p)) if nargout > 1 else _out(r)

    @_nargout
    def f_ttest2(self, x, y, *options, nargout=1):
        """``[h, p] = ttest2(x, y)``: do two samples share a mean? With
        ``'Vartype', 'unequal'`` their variances may differ."""
        from scipy import stats
        opts = {str(k).lower(): v for k, v in zip(options[::2], options[1::2],
                                                  strict=False)}
        if set(opts) - {"alpha", "vartype"}:
            raise MatlabError("ttest2: Evans knows 'Alpha' and 'Vartype'.")
        equal = str(opts.get("vartype", "equal")).lower() == "equal"
        p = float(stats.ttest_ind(_flat(x), _flat(y), equal_var=equal).pvalue)
        h = float(p <= float(_scalar_of(opts.get("alpha", 0.05))))
        return (h, p) if nargout > 1 else h

    def f_squareform(self, d):
        """The distances of ``pdist`` as a symmetric matrix, and back."""
        from scipy.spatial.distance import squareform
        a = np.asarray(d, float)
        return _out(squareform(a.reshape(-1) if 1 in _as2d(a).shape else a,
                               checks=False))

    def f_isoutlier(self, x, method="median"):
        """Elements more than three scaled MAD from the median, three
        standard deviations from the mean (``'mean'``), or 1.5
        interquartile ranges outside the quartiles (``'quartiles'``)."""
        return _out(_down(np.asarray(x, float),
                          lambda c: _outliers(self, c, str(method).lower()),
                          keep=True))

    def f_rmoutliers(self, x, method="median"):
        a = np.asarray(x, float)
        bad = _as2d(np.asarray(self.f_isoutlier(a, method)))
        two = _as2d(a)
        return _out(two[:, ~bad[0]] if two.shape[0] == 1
                    else two[~bad.any(axis=1)])

    def f_rssq(self, x):
        """The root of the sum of squares."""
        return _out(_down(np.abs(np.asarray(x)),
                          lambda c: np.sqrt(np.sum(c ** 2, 0))))

    def f_cconv(self, a, b, n=None):
        """Circular convolution of length ``n``."""
        full = np.convolve(_flat(a), _flat(b))
        size = full.size if n is None else _int(n, "N")
        full = np.pad(full, (0, -full.size % size))
        out = full.reshape(-1, size).sum(axis=0)
        return _out(out.reshape(-1, 1) if np.ndim(a) == 2
                    and np.shape(a)[1] == 1 else out)

    def f_dct(self, x):
        from scipy.fft import dct
        return _out(_down(np.asarray(x, float),
                          lambda c: dct(c, axis=0, norm="ortho"), keep=True))

    def f_idct(self, x):
        from scipy.fft import idct
        return _out(_down(np.asarray(x, float),
                          lambda c: idct(c, axis=0, norm="ortho"), keep=True))

    def f_gausswin(self, n, alpha=2.5):
        n = _int(n, "The window length")
        k = np.arange(n) - (n - 1) / 2
        return _out(np.exp(-0.5 * (float(_scalar_of(alpha)) * k
                                   / max((n - 1) / 2, 0.5)) ** 2)
                    .reshape(-1, 1))

    f_tukeywin = _window("tukey", 0.5)
    f_flattopwin = _window("flattop")
    f_blackmanharris = _window("blackmanharris")
    f_nuttallwin = _window("nuttall")
    f_bohmanwin = _window("bohman")
    f_barthannwin = _window("barthann")
    f_parzenwin = _window("parzen")
    f_chebwin = _window("chebwin", 100.0)

    # ── colours ─────────────────────────────────────────────────

    def f_rgb2hsv(self, c):
        from matplotlib.colors import rgb_to_hsv
        a = np.asarray(c)
        return _out(rgb_to_hsv(a / 255.0 if a.dtype == np.uint8
                               else a.astype(float)))

    def f_hsv2rgb(self, c):
        from matplotlib.colors import hsv_to_rgb
        return _out(hsv_to_rgb(np.asarray(c, float)))

    # ── plots and dates ─────────────────────────────────────────

    def f_surface(self, *args):
        """``surface`` draws as ``surf`` does, on the axes as they are."""
        figs = self.rt.figures
        held, figs.hold = figs.hold, True
        try:
            return self.f_surf(*args)
        finally:
            figs.hold = held

    def f_ishold(self, *_):
        return bool(self.rt.figures.hold)

    def f_isweekend(self, t):
        """Whether each date is a Saturday or a Sunday."""
        return _out(np.isin(np.asarray(self.f_weekday(t)), (1, 7)))

    def f_eomday(self, year, month):
        """The last day of a month."""
        y, m = np.broadcast_arrays(np.asarray(year, float),
                                   np.asarray(month, float))
        days = [float(calendar.monthrange(int(a), int(b))[1])
                for a, b in zip(y.reshape(-1), m.reshape(-1), strict=True)]
        return _out(np.array(days).reshape(y.shape))


def _down(a: np.ndarray, fn, keep: bool = False):
    """``fn`` over the columns, or over a row vector's elements."""
    m = _as2d(a)
    if m.shape[0] == 1:
        out = fn(m.T)
        return out.T if keep else out
    out = fn(m)
    return out if keep else out.reshape(1, -1)


def _outliers(lib, c: np.ndarray, method: str) -> np.ndarray:
    if method == "median":
        mid = np.nanmedian(c, axis=0)
        reach = 3 * 1.4826022185056018 * np.nanmedian(np.abs(c - mid), axis=0)
        return np.abs(c - mid) > reach
    if method == "mean":
        return np.abs(c - np.nanmean(c, axis=0)) > 3 * np.nanstd(
            c, axis=0, ddof=1)
    if method == "quartiles":
        q = np.array([[float(np.asarray(lib.f_quantile(col.reshape(-1, 1), p)))
                       for col in c.T] for p in (0.25, 0.75)])
        room = 1.5 * (q[1] - q[0])
        return (c < q[0] - room) | (c > q[1] + room)
    raise MatlabError("isoutlier: the method must be 'median', 'mean' or "
                      "'quartiles' in Evans.")


for _name in _INVERSES:
    setattr(CommonLibrary, f"f_{_name}d", _inverse(_name, True))
for _name in ("acot", "acsc", "asec"):
    setattr(CommonLibrary, f"f_{_name}", _inverse(_name, False))
for _name, _of in (("cotd", "tand"), ("secd", "cosd"), ("cscd", "sind"),
                   ("coth", "tanh"), ("sech", "cosh"), ("csch", "sinh")):
    setattr(CommonLibrary, f"f_{_name}", _reciprocal(_name, _of))
for _name, _fn in (("acoth", np.arctanh), ("asech", np.arccosh),
                   ("acsch", np.arcsinh)):
    setattr(CommonLibrary, f"f_{_name}", _inverse_hyperbolic(_name, _fn))
