"""
Course commands on models and signals.
======================================
Partial fractions, test signals, singular values, and the small conversions a
first control course uses.

A mixin of :class:`.matlab_runtime._Library`: each ``f_<name>`` method is
the MATLAB function ``<name>``. Import order and shape rules are as
:mod:`.lib_stats` explains.
"""

from __future__ import annotations

import math

import numpy as np

from ..core import interconnect
from . import matlab_runtime as _mr
from .figures import FigureSpec
from .lib_stats import _out
from .matlab_runtime import (
    Cell,
    MatlabError,
    Str,
    StrArray,
    Struct,
    StructArray,
    _as2d,
    _named,
    _nargout,
    _scalar_of,
)


def _vector(name: str, value) -> np.ndarray:
    """A coefficient vector, or MATLAB's kind of refusal."""
    try:
        v = np.asarray(value)
        if v.dtype.kind not in "biufc":
            raise ValueError
    except (TypeError, ValueError):
        raise MatlabError(f"{name}: the inputs must be numeric vectors.") from None
    if v.ndim > 1 and max(v.shape) != v.size:
        raise MatlabError(f"{name}: the inputs must be vectors.")
    return v.reshape(-1)


def _positive(name: str, what: str, value) -> float:
    x = np.asarray(value)
    if x.size != 1 or x.dtype.kind not in "biuf" or not (
            math.isfinite(float(x.reshape(-1)[0])) and float(x.reshape(-1)[0]) > 0):
        raise MatlabError(f"{name}: {what} must be a positive number.")
    return float(x.reshape(-1)[0])


def _no_dust(v: np.ndarray, size: np.ndarray) -> np.ndarray:
    """What is left of terms that cancel is zero: each coefficient is held
    against ``size``, what it could be if nothing cancelled."""
    v = np.asarray(v, complex)
    re, im = (np.where(np.abs(x) <= 1e-14 * size, 0.0, x) for x in (v.real, v.imag))
    return re + 1j * im if np.any(im) else re


def _column(v) -> object:
    return _out(np.asarray(v).reshape(-1, 1))


def _size(p: np.ndarray) -> np.ndarray:
    """What each coefficient of the polynomial with these roots could be:
    the same product with nothing cancelling."""
    return np.real(np.poly(-np.abs(p)))


def _sharpened(groups, monic: np.ndarray, size: np.ndarray):
    """The grouped roots moved to fit ``monic`` best (Gauss-Newton): the mean
    of a split root is off when another root is near."""
    roots = np.array([c for c, _ in groups])
    times = np.array([m for _, m in groups])
    if np.all(times == 1):
        return groups

    def off(z):
        return (np.poly(np.repeat(z, times)) - monic) / size
    best, miss = roots, np.abs(off(roots)).max()
    for _ in range(6):
        slopes = np.array([-m * np.r_[0, np.poly(np.repeat(
            roots, times - (np.arange(times.size) == i)))]
            for i, m in enumerate(times)]).T / size[:, None]
        roots = roots - np.linalg.lstsq(slopes, off(roots), rcond=None)[0]
        now = np.abs(off(roots)).max()
        if not now < miss:
            break
        best, miss = roots, now
    return list(zip(best, times.tolist(), strict=True))


def _grouped_roots(a: np.ndarray) -> list[tuple[complex, int]]:
    """The roots of ``a`` with their multiplicity.

    Rounding splits a root of multiplicity m into m close ones. Roots are put
    together only if the polynomial they give is still ``a``, so two poles
    that are merely close stay two."""
    full = a.size
    a = np.trim_zeros(a, "b")
    at_zero = [(0j, full - a.size)] if full > a.size else []
    if a.size == 1:
        return at_zero
    p = np.roots(a).astype(complex)
    monic = a / a[0]
    for reach in (*np.logspace(-1.3, -8, 20), 0.0):
        left, groups = list(range(p.size)), []
        while left:
            group = [left.pop(0)]
            for i in group:
                near = [j for j in left if abs(p[j] - p[i])
                        <= reach * min(abs(p[i]), abs(p[j]))]
                group += near
                left = [j for j in left if j not in near]
            groups.append((np.mean(p[group]), len(group)))
        if not reach:
            break
        groups = _sharpened(groups, monic, _size(p))
        # Exact pairs again, and no imaginary part from rounding.
        if not np.any(np.imag(a)):
            groups = [(c.real + 0j if abs(c.imag) <= 1e-9 * abs(c) else c, m)
                      for c, m in groups]
        again = np.poly(np.repeat([c for c, _ in groups], [m for _, m in groups]))
        if np.all(np.abs(again - monic) <= 1e-11 * _size(p)):
            break
    return groups + at_zero


def _principal_part(b: np.ndarray, lead, pole, m: int, others) -> np.ndarray:
    """The residues at ``pole`` for the powers 1 to ``m``: the first terms of
    b/(the other factors), written in powers of t = s - pole."""
    top, rest = np.zeros(m, complex), np.array(b, complex)
    for i in range(min(m, rest.size)):         # one synthetic division each
        for k in range(1, rest.size):
            rest[k] += pole * rest[k - 1]
        top[i], rest = rest[-1], rest[:-1].copy()
    under = np.zeros(m, complex)
    under[0] = lead
    for q in others:                           # times (t + pole - q)
        under = (pole - q) * under + np.concatenate([[0], under[:-1]])
    out = np.zeros(m, complex)
    for i in range(m):
        out[i] = (top[i] - np.dot(under[1:i + 1], out[:i][::-1])) / under[0]
    return out[::-1]


def _partial_fractions(b: np.ndarray, a: np.ndarray):
    """``(r, p, k)``, the largest poles first and the terms of a repeated pole
    together, by rising power."""
    a = np.trim_zeros(a, "f")
    if not a.size:
        raise MatlabError("residue: the denominator must not be zero.")
    b = np.trim_zeros(b, "f")
    k = np.polydiv(b, a)[0] if b.size >= a.size else np.zeros(0)
    if a.size == 1:
        return np.zeros(0), np.zeros(0), k
    groups = sorted(_grouped_roots(a), key=lambda g: (
        -float(f"{abs(g[0]):.9g}"), float(f"{abs(g[0].imag):.9g}"),
        -np.sign(g[0].imag)))
    r, p = [], []
    for n, (pole, m) in enumerate(groups):
        others = [q for i, (q, times) in enumerate(groups) if i != n
                  for _ in range(times)]
        r += list(_principal_part(b if b.size else np.zeros(1), a[0], pole, m, others))
        p += [pole] * m
    r, p = np.array(r), np.array(p)
    if not np.any(np.imag(p)) and not (np.any(np.imag(a)) or np.any(np.imag(b))):
        r = r.real
    return r, (p if np.any(np.imag(p)) else p.real), k


def _back_together(r: np.ndarray, p: np.ndarray, k: np.ndarray):
    """``(b, a)`` of the sum: the second time a pole comes is its square."""
    same = np.abs(p[:, None] - p[None, :]) <= 1e-9 * np.abs(p)
    a = np.atleast_1d(np.poly(p))
    b = np.convolve(k, a) if k.size else np.zeros(1)
    size = np.convolve(np.abs(k), _size(p)) if k.size else np.zeros(1)
    for i in range(p.size):
        rest = np.delete(p, np.flatnonzero(same[i, :i + 1]))
        b = np.polyadd(b, r[i] * np.atleast_1d(np.poly(rest)))
        size = np.polyadd(size, abs(r[i]) * np.atleast_1d(_size(rest)))
    return _no_dust(b, size), _no_dust(a, _size(p))


class ControlLibrary:
    """Commands of a first control course."""

    # ── polynomials ─────────────────────────────────────────────

    @_nargout
    def f_residue(self, *args, nargout=1):
        """``[r, p, k] = residue(b, a)``, and ``[b, a] = residue(r, p, k)``."""
        if len(args) == 2:
            b, a = (_vector("residue", v) for v in args)
            r, p, k = _partial_fractions(b, a)
            out = (_column(r), _column(p),
                   _out(k.reshape(1, -1)) if k.size else np.zeros((0, 0)))
            return out[:nargout] if nargout >= 2 else out[0]
        if len(args) != 3:
            raise MatlabError("residue takes a numerator and a denominator, "
                              "residue(b, a), or the three parts to put back "
                              "together, residue(r, p, k).")
        r, p, k = (_vector("residue", v) for v in args)
        if r.size != p.size:
            raise MatlabError("residue: r and p must have the same length.")
        b, a = _back_together(r, p, k) if r.size else (k, np.ones(1))
        out = tuple(_out(np.atleast_1d(v).reshape(1, -1)) for v in (b, a))
        return out[:nargout] if nargout >= 2 else out[0]

    @_nargout
    def f_ord2(self, wn, z, nargout=1):
        """``[num, den] = ord2(wn, z)`` or ``[A, B, C, D] = ord2(wn, z)``:
        the model 1/(s^2 + 2*z*wn*s + wn^2)."""
        wn, z = (float(np.real(_scalar_of(v))) for v in (wn, z))
        if nargout > 2:
            return (np.array([[0.0, 1.0], [-wn**2, -2 * z * wn]]),
                    np.array([[0.0], [1.0]]), np.array([[1.0, 0.0]]), 0.0)[:nargout]
        out = (1.0, np.array([[1.0, 2 * z * wn, wn**2]]))
        return out if nargout == 2 else out[0]

    def f_db2pow(self, y):
        return _out(10 ** (np.asarray(y, float) / 10))

    def f_pow2db(self, x):
        x = np.asarray(x, float)
        if np.any(x < 0):
            raise MatlabError("pow2db: a power must not be negative.")
        with np.errstate(divide="ignore"):
            return _out(10 * np.log10(x))

    # ── signals ─────────────────────────────────────────────────

    @_nargout
    def f_gensig(self, kind, tau, Tf=None, Ts=None, nargout=1):
        """
        ``[u, t] = gensig(type, tau, Tf, Ts)``: a ``'sine'``, ``'square'`` or
        ``'pulse'`` of period ``tau``, for five periods unless told otherwise.
        The square is 0 in the first half of each period and 1 in the second.
        """
        name = str(kind).lower() if isinstance(kind, (str, Str)) else ""
        name = next((k for k in ("sine", "square", "pulse")
                     if len(name) >= 2 and k.startswith(name[:2])), None)
        if name is None:
            raise MatlabError("gensig: the signal is 'sine', 'square' or 'pulse'.")
        tau = _positive("gensig", "the period", tau)
        end = 5 * tau if Tf is None else _positive("gensig", "the duration", Tf)
        dt = tau / 64 if Ts is None else _positive("gensig", "the sample time", Ts)
        t = dt * np.arange(math.floor(end / dt * (1 + 1e-12) + 1e-9) + 1)
        # The place in the period, with a sample on its end counted as the start.
        place = np.mod(t / tau, 1.0)
        place[place > 1 - 1e-9] = 0.0
        if name == "sine":
            u = np.sin(2 * np.pi * t / tau)
        elif name == "square":
            u = (place >= 0.5 - 1e-9).astype(float)
        else:
            u = (place * tau < dt * (1 - 1e-9)).astype(float)
        return (_column(u), _column(t)) if nargout >= 2 else _column(u)

    def f_lsiminfo(self, y, t=None, *rest):
        """
        ``lsiminfo(y, t, yfinal, yinit)``: when a response settles, and its
        extremes. ``yfinal`` is the last sample and ``yinit`` 0 unless given.
        """
        rest, level = list(rest), 0.02
        for i, v in enumerate(rest):
            if isinstance(v, (str, Str)):
                if len(rest) != i + 2 or str(v).lower() != "settlingtimethreshold":
                    raise MatlabError("lsiminfo: the only option is "
                                      "'SettlingTimeThreshold'.")
                level = float(_scalar_of(rest[i + 1]))
                if not 0 < level < 1:
                    raise MatlabError("lsiminfo: the threshold must be "
                                      "between 0 and 1.")
                rest = rest[:i]
                break
        if len(rest) > 2:
            raise _mr.too_many_inputs()
        Y = _as2d(np.asarray(y, float))
        Y = Y.reshape(-1, 1) if Y.shape[0] == 1 else Y
        if not Y.size:
            raise MatlabError("lsiminfo: the response must not be empty.")
        T = np.arange(len(Y), dtype=float) if t is None \
            else np.asarray(t, float).reshape(-1)
        if T.size != len(Y):
            raise MatlabError("lsiminfo: the time vector must have one time "
                              "for each sample of the response.")
        given = []
        for value, default in zip(rest + [None] * (2 - len(rest)),
                                  (Y[-1], np.zeros(Y.shape[1])), strict=True):
            v = np.asarray([] if value is None else value, float).reshape(-1)
            if v.size not in (0, 1, Y.shape[1]):
                raise MatlabError("lsiminfo: yfinal and yinit must have one "
                                  "value for each response.")
            given.append(np.broadcast_to(v, Y.shape[1]) if v.size else default)
        infos = [_signal_info(T, column, float(last), float(first), level)
                 for column, last, first in zip(Y.T, *given, strict=True)]
        return infos[0] if len(infos) == 1 else StructArray(infos, rows=len(infos))

    # ── models ──────────────────────────────────────────────────

    def f_filt(self, num, den=1.0, Ts=-1):
        """
        ``filt(num, den, Ts)``: a sampled transfer function from coefficients
        in rising powers of z^-1, as filters are written.
        """
        import control as ctl
        num, den = (_vector("filt", v).astype(float) for v in (num, den))
        n = max(num.size, den.size)
        num, den = (np.concatenate([v, np.zeros(n - v.size)]) for v in (num, den))
        if not den.any():
            raise MatlabError("filt: the denominator must not be zero.")
        ts = float(_scalar_of(Ts))
        if ts != -1:
            ts = _positive("filt", "the sample time", Ts)
        # Powers of z both polynomials share are not part of the model.
        while n > 1 and num[-1] == 0 and den[-1] == 0:
            num, den, n = num[:-1], den[:-1], n - 1
        return ctl.tf(num, den, True if ts == -1 else ts)

    @_nargout
    def f_piddata(self, sys, nargout=1):
        """``[Kp, Ki, Kd, Tf, Ts] = piddata(C)``: the gains of a PID."""
        _mr._need_lti(self, "piddata", sys)
        dt = getattr(sys, "dt", 0) or 0
        gains = [getattr(sys, g, None) for g in ("Kp", "Ki", "Kd", "Tf")]
        if any(g is None for g in gains):
            gains = _parallel_gains(sys)
        out = (*map(float, gains), -1.0 if dt is True else float(dt))
        return out[:nargout] if nargout >= 2 else out[0]

    @_nargout
    def f_tzero(self, *args, nargout=1):
        """``[z, nrank] = tzero(sys)`` or ``tzero(A, B, C, D)``: the invariant
        zeros, and the normal rank of the model."""
        if len(args) >= 4:
            sys = self.f_ss(*args[:4])
        elif len(args) == 1:
            sys = args[0]
        else:
            raise MatlabError("tzero takes a model, or A, B, C and D.")
        _mr._need_lti(self, "tzero", sys)
        zeros = _invariant_zeros(sys)
        if nargout < 2:
            return _column(zeros) if zeros.size else np.zeros((0, 1))
        rank = max(int(np.linalg.matrix_rank(np.atleast_2d(
            np.asarray(sys(p), complex).reshape(sys.noutputs, sys.ninputs))))
            for p in (0.7312 + 1.1713j, 1.9173 - 0.6131j))
        return (_column(zeros) if zeros.size else np.zeros((0, 1)), float(rank))

    # ── the apps, by their newer names ──────────────────────────

    def f_linearSystemAnalyzer(self, *args):
        return _mr.api.ltiview(*args)

    def f_controlSystemDesigner(self, *args):
        return _mr.api.sisotool(*args)

    def f_pidTuner(self, *args):
        return _mr.api.pidtuner(*args)

    # ── models wired together ───────────────────────────────────

    def f_append(self, *systems):
        """``append(sys1, sys2, ...)``: the models as one, with nothing
        between them."""
        if not systems:
            raise MatlabError("Not enough input arguments.", "MATLAB:minrhs")
        return _wired("append", interconnect.append, *systems)

    def f_connect(self, *args):
        """``connect(sys1, ..., inputs, outputs)`` joins signals of the same
        name; ``connect(sys, Q, inputs, outputs)`` follows the table ``Q``."""
        if len(args) == 4 and _mr._is_lti(args[0]) and not _mr._is_lti(args[1]) \
                and not any(isinstance(a, (str, Cell)) for a in args):
            return _wired("connect", interconnect.by_index, *args)
        systems = [a for a in args if _mr._is_lti(a)]
        names = args[len(systems):]
        if not systems or len(names) != 2 or any(map(_mr._is_lti, names)):
            raise MatlabError("connect takes the blocks, then the names of the "
                              "inputs and of the outputs: "
                              "connect(G, C, S, 'r', 'y').")
        ins, outs = ([_mr._as_text(v) for v in n] if isinstance(n, Cell)
                     else [_mr._as_text(n)] for n in names)
        return _wired("connect", interconnect.by_name, systems, ins, outs)

    def f_sumblk(self, formula, *sizes):
        """``sumblk('e = r - y')``: a sum of signals, for ``connect``."""
        if sizes:
            raise MatlabError("sumblk: Evans sums single signals. Write one "
                              "sum for each channel.")
        return _wired("sumblk", interconnect.sum_block, _mr._as_text(formula))

    def f_augstate(self, sys):
        """``augstate(sys)``: the states after the outputs."""
        import control as ctl
        full = _mr._state_model("augstate", sys)
        return ctl.ss(sys.A, sys.B, np.vstack([sys.C, full.C]),
                      np.vstack([sys.D, full.D]), sys.dt)

    def f_reg(self, sys, K, L):
        """``reg(sys, K, L)``: the regulator u = -K*x of a state feedback and
        an observer, from the measurement y to the input u. Close the loop
        with positive feedback, ``feedback(sys, reg(sys, K, L), +1)``."""
        import control as ctl
        _mr._state_model("reg", sys)
        K, L = (_as2d(np.asarray(v, float)) for v in (K, L))
        n, nu, ny = sys.nstates, sys.ninputs, sys.noutputs
        if K.shape != (nu, n) or L.shape != (n, ny):
            raise MatlabError(f"reg: K must be {nu}-by-{n} and L {n}-by-{ny} "
                              f"for this model.")
        A, B, C, D = (np.asarray(m, float) for m in (sys.A, sys.B, sys.C, sys.D))
        return ctl.ss(A - B @ K - L @ C + L @ D @ K, L, -K,
                      np.zeros((nu, ny)), sys.dt)

    def f_d2d(self, sys, Ts, method="zoh"):
        """``d2d(sys, Ts)``: the sampled model at another sample time."""
        import control as ctl
        _mr._need_lti(self, "d2d", sys)
        if not ctl.isdtime(sys, strict=True) or sys.dt is True:
            raise MatlabError("d2d: the model must be sampled, with a known "
                              "sample time.")
        return _mr.api.c2d(_mr.api.d2c(sys, method),
                          _positive("d2d", "the sample time", Ts), method)

    @_nargout
    def f_rlocfind(self, sys, p=None, nargout=1):
        """``[k, poles] = rlocfind(sys, p)``: the gain 1/|G(p)|, which
        puts a closed-loop pole on ``p`` if it is a point of the root locus."""
        _mr._need_lti(self, "rlocfind", sys)
        if p is None:
            raise MatlabError("rlocfind without a point waits for a click, "
                              "which Evans does not do here. Give the point, "
                              "rlocfind(G, -1+2i), or drag a pole on the root "
                              "locus in Analyse.")
        if sys.ninputs * sys.noutputs != 1:
            raise MatlabError("rlocfind: the model must have one input and one "
                              "output.")
        G = _mr._to_tf(sys)
        num, den = (np.asarray(v, float) for v in (G.num[0][0], G.den[0][0]))
        points = np.asarray(p, complex).reshape(-1)
        with np.errstate(divide="ignore"):
            gains = np.abs(np.polyval(den, points)) / np.abs(np.polyval(num, points))
        if nargout < 2:
            return _out(gains.reshape(1, -1))
        width = max(den.size, num.size)
        den, num = (np.concatenate([np.zeros(width - v.size), v]) for v in (den, num))
        order = max(np.trim_zeros(v, "f").size for v in (den, num)) - 1

        def at(k):          # an infinite gain: the zeros, and the rest at infinity
            found = np.roots(num if np.isinf(k) else den + k * num)
            return np.r_[found, np.full(order - found.size, np.inf)]
        poles = np.array([at(k) for k in gains]).T
        return _out(gains.reshape(1, -1)), _out(poles)

    # ── frequency response ──────────────────────────────────────

    @_named
    @_nargout
    def f_bodemag(self, *args, nargout=1, names=None):
        """``bodemag(sys1, sys2, ..., w)``: the gain of a Bode diagram alone."""
        if nargout:
            raise MatlabError("bodemag only draws. For the numbers, use "
                              "[mag, phase, w] = bode(sys).")
        systems, labels, rest, _ = self._systems(args, names)
        _mr._need_system("bodemag", args, systems)
        if any(self._is_mimo(g) for g in systems):
            self._frequency_panels(self.f_bodemag, "Bode Diagram", systems,
                                   labels, self._freq_grid(rest), None)
            return None
        w = self._freq_grid(rest)
        grids = [_mr.api.bode(g, w=w, plot=False) for g in systems]
        if w is None and len(systems) > 1:
            w = np.logspace(math.log10(min(float(g[2][0]) for g in grids)),
                            math.log10(max(float(g[2][-1]) for g in grids)), 800)
            grids = [_mr.api.bode(g, w=w, plot=False) for g in systems]
        spec = FigureSpec("xy", "Bode Diagram", "ω (rad/s)", "Magnitude (dB)")
        spec.extra["logx"] = True
        for i, (system, (mag, _phase, omega)) in enumerate(
                zip(systems, grids, strict=True)):
            with np.errstate(divide="ignore"):
                spec.add(omega, 20 * np.log10(np.asarray(mag).reshape(-1)),
                         labels[i] or _mr.api._name(system, i))
        _mr.api.emit(spec)
        return None

    @_named
    @_nargout
    def f_sigma(self, *args, nargout=1, names=None):
        """``[sv, w] = sigma(sys, w, type)``: the singular values of the
        frequency response, largest first, one column per frequency."""
        systems, labels, rest, _ = self._systems(args, names)
        _mr._need_system("sigma", args, systems)
        kind = 0
        if len(rest) > 1:
            kind = int(_scalar_of(rest[1]))
            if kind not in (0, 1, 2, 3):
                raise MatlabError("sigma: the type is 1, 2 or 3.")
        if kind and any(g.noutputs != g.ninputs for g in systems):
            raise MatlabError("sigma: types 1 to 3 need as many inputs as "
                              "outputs.")
        given = rest[:1] if rest and np.size(rest[0]) else []
        if given and isinstance(given[0], Cell):
            given = [Cell(list(given[0]))] if len(given[0]) == 2 else given
        w = self._freq_grid(given)
        if w is None:
            w = self._sigma_grid(systems)
        values = [_singular_values(self.f_freqresp(g, w), g, w.size, kind)
                  for g in systems]
        if nargout == 0:
            spec = FigureSpec("xy", "Singular Values", "ω (rad/s)",
                              "Singular values (dB)")
            spec.extra["logx"] = True
            for i, (system, sv) in enumerate(zip(systems, values, strict=True)):
                for k, row in enumerate(sv):
                    with np.errstate(divide="ignore"):
                        spec.add(w, 20 * np.log10(row), "" if k else
                                 labels[i] or _mr.api._name(system, i),
                                 color_index=i)
            _mr.api.emit(spec)
            return None
        out = (_out(values[0]), _column(w))
        return out[:nargout] if nargout >= 2 else out[0]

    f_sigmaplot = f_sigma

    def _sigma_grid(self, systems) -> np.ndarray:
        """One grid wide enough for every channel of every model."""
        ends = []
        for g in systems:
            for i in range(g.noutputs):
                for j in range(g.ninputs):
                    channel = g[i, j] if self._is_mimo(g) else g
                    if not np.any(np.asarray(self.f_freqresp(channel, 1.0))) \
                            and not np.any(np.asarray(self.f_freqresp(channel, 0.1))):
                        continue                       # a channel that is zero
                    omega = np.asarray(_mr.api.bode(channel, plot=False)[2], float)
                    ends += [omega[omega > 0].min(), omega.max()]
        lo, hi = (min(ends), max(ends)) if ends else (0.01, 100.0)
        return np.logspace(math.log10(lo), math.log10(hi), 400)

    # ── text ────────────────────────────────────────────────────

    def f_splitlines(self, s):
        """``splitlines(str)``: a column with one entry per line."""
        if isinstance(s, (Cell, StrArray)):
            if len(s) == 1:
                s = s[0]
            elif not len(s) or 1 not in s.dims or s.dims[1] != 1:
                raise MatlabError("splitlines: Evans splits one text or a "
                                  "column of them.")
        many = list(s) if isinstance(s, (Cell, StrArray)) else [s]
        if not all(isinstance(x, str) for x in many):
            raise MatlabError("splitlines: the input must be text.")
        rows = [_lines(str(x)) for x in many]
        if len({len(row) for row in rows}) != 1:
            raise MatlabError("splitlines: every element must have the same "
                              "number of lines.")
        if len(rows) == 1:                             # one text: a column
            parts, height = rows[0], len(rows[0])
        else:                                          # one row for each text
            parts, height = [x for column in zip(*rows, strict=True)
                             for x in column], len(rows)
        if isinstance(s, (Str, StrArray)):
            parts = [Str(x) for x in parts]
            return parts[0] if len(parts) == 1 else StrArray(parts, rows=height)
        return Cell(parts, rows=height)


def _lines(text: str) -> list[str]:
    return text.replace("\r\n", "\n").replace("\r", "\n").split("\n")


def _signal_info(t, y, final: float, first: float, level: float) -> Struct:
    error = np.abs(y - final)

    def settled(band: float) -> float:
        outside = np.nonzero(~(error <= band))[0]
        if not outside.size:
            return float(t[0])
        k = int(outside[-1])
        if k + 1 >= t.size:
            return math.nan
        a, b = error[k], error[k + 1]              # between the two samples
        return float(t[k] + (t[k + 1] - t[k]) * ((a - band) / (a - b)
                                                 if a != b else 1.0))

    away = np.abs(y - first)
    low, high, peak = int(np.argmin(y)), int(np.argmax(y)), int(np.argmax(away))
    return Struct(TransientTime=settled(level * float(error.max())),
                  SettlingTime=settled(level * abs(final - first)),
                  Peak=float(away[peak]), PeakTime=float(t[peak]),
                  Min=float(y[low]), MinTime=float(t[low]),
                  Max=float(y[high]), MaxTime=float(t[high]))


def _wired(name: str, build, *args):
    try:
        return build(*args)
    except (ValueError, TypeError) as exc:
        raise MatlabError(f"{name}: {exc}") from None


def _parallel_gains(sys) -> list[float]:
    """Kp, Ki, Kd and Tf of a transfer function that is a continuous PID."""
    refusal = MatlabError("piddata: this model is not a PID controller. A "
                          "parallel PID is Kp + Ki/s + Kd*s/(Tf*s + 1).")
    if getattr(sys, "dt", 0) or sys.ninputs * sys.noutputs != 1:
        raise refusal
    G = _mr._to_tf(sys)
    num, den = (np.trim_zeros(np.asarray(v, float), "f")
                for v in (G.num[0][0], G.den[0][0]))
    while num.size > 1 and den.size > 1 and num[-1] == den[-1] == 0:
        num, den = num[:-1], den[:-1]
    if num.size > 3 or den.size > 3 or (num.size == 3 and den.size < 2):
        raise refusal
    n0, n1, n2 = (*num[::-1], 0.0, 0.0, 0.0)[:3]
    d0, d1, d2 = (*den[::-1], 0.0, 0.0, 0.0)[:3]
    if d0 == 0:                                    # (n2 s^2 + n1 s + n0)/(s(Tf s + 1))
        if not d1:
            raise refusal
        Tf, Ki = d2 / d1, n0 / d1
        Kp = n1 / d1 - Ki * Tf
        Kd = n2 / d1 - Kp * Tf
    else:                                          # no integrator
        if d2 or n2 and d1:
            raise refusal
        Tf, Ki, Kp = d1 / d0, 0.0, n0 / d0
        Kd = n1 / d0 - Kp * Tf
    if Tf < 0:
        raise refusal
    return [Kp, Ki, Kd, Tf]


def _invariant_zeros(sys) -> np.ndarray:
    """The values of s where the system matrix [A - sI, B; C, D] loses rank."""
    import control as ctl

    from ..core import statespace
    if isinstance(sys, ctl.StateSpace):
        return np.asarray(statespace._invariant_zeros(sys)).reshape(-1)
    if sys.ninputs * sys.noutputs != 1:
        raise MatlabError("tzero: give a MIMO model in state space, "
                          "tzero(ss(A, B, C, D)).")
    return np.asarray(_mr.api.zero(sys)).reshape(-1)


def _singular_values(response, sys, count: int, kind: int) -> np.ndarray:
    H = np.asarray(response, complex).reshape(sys.noutputs, sys.ninputs, count)
    H = np.moveaxis(H, -1, 0)

    def at(M):
        try:
            if kind in (1, 3):
                M = np.linalg.inv(M) if np.all(np.isfinite(M)) or M.size > 1 \
                    else np.zeros((1, 1))
            if kind in (2, 3):
                M = np.eye(sys.ninputs) + M
            if np.all(np.isfinite(M)):
                return np.linalg.svd(M, compute_uv=False)
        except np.linalg.LinAlgError:
            pass
        # At a pole on the axis the largest gain is infinite, and the others
        # have no value that floating point can tell.
        return np.r_[np.inf, np.full(min(M.shape) - 1, np.nan)]
    return np.array([at(M) for M in H]).reshape(count, -1).T
