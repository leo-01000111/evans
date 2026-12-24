"""
Functions courses and shared scripts expect.
============================================
``pdepe``, ``gallery``, one-call filters (``lowpass`` and the rest),
``audioplayer``, probability distribution objects, and the small helpers of
scripts written for the desktop: ``inputname``, ``dataTipTextRow``,
``rotate3d``.

A mixin of :class:`.matlab_runtime._Library`, imported the way
:mod:`.lib_stats` explains.
"""

from __future__ import annotations

import os
import re
import sys

import numpy as np

from .lib_maths import _DISTRIBUTIONS, _flat, _parameters, _whole
from .lib_stats import _matrix, _out
from .matlab_runtime import (
    MatlabError,
    Str,
    Struct,
    _as_text,
    _nargout,
    _scalar_of,
)

#: The MATLAB release whose results Evans's are checked against.
RELEASE = "R2023a"

#: Files ``open`` and ``edit`` show in the app.
_SHOWN = (".m", ".mlx", ".evx", ".fmdl", ".txt", ".csv", ".py")


def _release(name) -> str:
    text = _as_text(name)
    if not re.fullmatch(r"R\d{4}[ab]", text):
        raise MatlabError(f"'{text}' is not a release name such as 'R2023a'.")
    return text


# ── inputname ─────────────────────────────────────────────────────

def _calls(source: str, name: str) -> list[list[str]]:
    """The arguments, as written, of each call to ``name`` in ``source``."""
    found = (_call_arguments(source, at.end()) for at in re.finditer(
        rf"(?<![\w.]){re.escape(name)}\s*\(", source))
    return [args for args in found if args is not None]


def _call_arguments(source: str, start: int) -> list[str] | None:
    depth, quote, piece, out = 0, "", "", []
    for k in range(start, len(source)):
        c = source[k]
        if quote:
            quote = "" if c == quote else quote
        elif c == '"' or c == "'" and not re.search(r"[\w)\]}'.]$",
                                                     source[:k]):
            quote = c
        elif c in "([{":
            depth += 1
        elif c in ")]}":
            if depth == 0:
                out.append(piece.strip())
                return out
            depth -= 1
        elif c == "," and depth == 0:
            out.append(piece.strip())
            piece = ""
            continue
        piece += c
    return None


# ── objects ───────────────────────────────────────────────────────

class AudioPlayer:
    """``audioplayer(y, Fs)``: sound to ``play`` and ``stop``."""

    ml_class = "audioplayer"

    def __init__(self, y, fs) -> None:
        self.data = y
        self.SampleRate = fs
        self.TotalSamples = max(np.shape(y) or (1,))
        self.NumChannels = min(np.shape(y)) if np.ndim(y) > 1 else 1
        self.until = 0.0

    @property
    def Running(self) -> str:                         # noqa: N802
        import time
        return "on" if time.monotonic() < self.until else "off"

    def __repr__(self) -> str:
        return (f"  audioplayer with properties:\n\n"
                f"      SampleRate: {self.SampleRate:g}\n"
                f"    TotalSamples: {self.TotalSamples}\n"
                f"     NumChannels: {self.NumChannels}\n"
                f"         Running: '{self.Running}'")


#: makedist's names and their parameters: MATLAB's short name, and each
#: parameter with its default.
_NAMED = {
    "normal": ("norm", (("mu", 0.0), ("sigma", 1.0))),
    "gamma": ("gam", (("a", 1.0), ("b", 1.0))),
    "exponential": ("exp", (("mu", 1.0),)),
    "uniform": ("unif", (("Lower", 0.0), ("Upper", 1.0))),
    "binomial": ("bino", (("N", 1.0), ("p", 0.5))),
    "poisson": ("poiss", (("lambda", 1.0),)),
    "beta": ("beta", (("a", 1.0), ("b", 1.0))),
    "lognormal": ("logn", (("mu", 0.0), ("sigma", 1.0))),
    "weibull": ("wbl", (("A", 1.0), ("B", 1.0))),
    "rayleigh": ("rayl", (("B", 1.0),)),
}


class Distribution:
    """``makedist(name, ...)``: a distribution with its parameters."""

    def __init__(self, name: str, values: dict) -> None:
        self.DistributionName = name.capitalize()
        self.short, self.names = _NAMED[name]
        self.values = values
        self.ml_class = f"prob.{self.DistributionName}Distribution"

    def _ml_field(self, rt, name: str):
        if name == "DistributionName":
            return self.DistributionName
        if name in self.values:
            return self.values[name]
        raise MatlabError(f"Unrecognized method, property, or field '{name}' "
                          f"for class '{self.ml_class}'.")

    def frozen(self):
        from scipy import stats
        values, make = _parameters(self.short, list(self.values.values()))
        return getattr(stats, _DISTRIBUTIONS[self.short][0])(**make(*values))

    def __repr__(self) -> str:
        rows = "\n".join(f"    {k:>5} = {v:g}" for k, v in self.values.items())
        return f"  {self.DistributionName} distribution\n{rows}"


def _distribution(d, params):
    """The SciPy distribution of an object, or of a name and parameters."""
    if isinstance(d, Distribution):
        return d.frozen(), list(params)
    low = _as_text(d).lower() if isinstance(d, str) else ""
    short = _NAMED[low][0] if low in _NAMED else low
    if short not in _DISTRIBUTIONS:
        raise MatlabError(f"Unrecognized distribution name '{d}'."
                          if low else "The first input must be a "
                          "distribution object or name.")
    count = _DISTRIBUTIONS[short][2].__code__.co_argcount
    x, rest = params[0], params[1:]
    from scipy import stats
    values, make = _parameters(short, list(rest[:count]))
    return getattr(stats, _DISTRIBUTIONS[short][0])(**make(*values)), \
        [x, *rest[count:]]


# ── cvpartition ───────────────────────────────────────────────────

class Partition:
    """``cvpartition``: which rows are for training and which for testing."""

    ml_class = "cvpartition"

    def __init__(self, kind: str, fold: np.ndarray, count: int) -> None:
        self.Type, self.fold, self.NumTestSets = kind, fold, count

    def test(self, k: int) -> np.ndarray:
        if not 1 <= k <= self.NumTestSets:
            raise MatlabError(f"The test set number must be from 1 to "
                              f"{self.NumTestSets}.")
        return self.fold == k

    def _ml_field(self, rt, name: str):
        sizes = [float(self.test(k + 1).sum())
                 for k in range(self.NumTestSets)]
        n = float(self.fold.size)
        fields = {"Type": self.Type, "NumObservations": n,
                  "NumTestSets": float(self.NumTestSets),
                  "TestSize": _out(np.array([sizes])),
                  "TrainSize": _out(n - np.array([sizes]))}
        if name in fields:
            return fields[name]
        raise MatlabError(f"Unrecognized method, property, or field '{name}' "
                          f"for class 'cvpartition'.")

    def __repr__(self) -> str:
        return (f"  {self.Type} cross validation partition\n"
                f"    NumObservations: {self.fold.size}\n"
                f"        NumTestSets: {self.NumTestSets}")


def _partition_set(c, k, name: str):
    if not isinstance(c, Partition):
        raise MatlabError(f"{name} needs a cvpartition.")
    return c.test(1 if k is None else int(_scalar_of(k)))


# ── pdepe ─────────────────────────────────────────────────────────

def _dae(rhs, y0, times, rtol, atol):
    """
    ``y' = f(t, y)``, except where the second output of ``rhs`` is 0: there
    ``f = 0`` must hold (a boundary condition). By the L-stable three-stage
    Radau method with step doubling.
    """
    from scipy.linalg import lu_factor, lu_solve
    r6 = np.sqrt(6.0)
    A = np.array([[(88 - 7 * r6) / 360, (296 - 169 * r6) / 1800,
                   (-2 + 3 * r6) / 225],
                  [(296 + 169 * r6) / 1800, (88 + 7 * r6) / 360,
                   (-2 - 3 * r6) / 225],
                  [(16 - r6) / 36, (16 + r6) / 36, 1 / 9]])
    c = np.array([(4 - r6) / 10, (4 + r6) / 10, 1.0])
    n = y0.size

    def jacobian(t, y, f0):
        J = np.empty((n, n))
        for k in range(n):
            d = 1.5e-8 * max(1.0, abs(y[k]))
            z = y.copy()
            z[k] += d
            J[:, k] = (rhs(t, z)[0] - f0) / d
        return J

    def step(t, y, h):
        f0, M = rhs(t, y)
        J = jacobian(t, y, f0)
        lu = lu_factor(np.kron(np.eye(3), np.diag(M)) - h * np.kron(A, J))
        Z = np.zeros((3, n))
        for _ in range(12):
            F = np.array([rhs(t + ci * h, y + z)[0]
                          for ci, z in zip(c, Z, strict=True)])
            res = h * A @ F - M * Z
            dz = lu_solve(lu, res.reshape(-1)).reshape(3, n)
            if not np.all(np.isfinite(dz)):
                return None
            Z += dz
            if np.max(np.abs(dz) / (atol + rtol * np.abs(y))) < 0.01:
                return y + Z[2]
        return None

    out = [y0.copy()]
    t, y = times[0], y0.copy()
    h = min((times[-1] - t) / 100, times[1] - t)
    for target in times[1:]:
        while t < target - 1e-14 * max(1.0, abs(target)):
            left = target - t
            h_now = min(h, left)
            whole = step(t, y, h_now)
            half = step(t, y, h_now / 2) if whole is not None else None
            fine = step(t + h_now / 2, half, h_now / 2) \
                if half is not None else None
            if fine is None:
                h = h_now / 4
                err = np.inf
            else:
                err = np.sqrt(np.mean(((fine - whole) / (
                    atol + rtol * np.maximum(np.abs(y), np.abs(fine)))) ** 2))
                if err <= 1:
                    t, y = (target if h_now == left else t + h_now), fine
                grown = h_now * min(4.0, max(0.2, 0.9 * max(err, 1e-10)
                                              ** -0.25))
                # A step cut short by an output time says little about the
                # step the solution allows.
                h = grown if err > 1 or h_now == h else max(h, grown)
            if h < 1e-14 * max(1.0, abs(t), times[-1] - times[0]):
                raise MatlabError(
                    f"pdepe: time integration has failed at t = {t:g}. The "
                    f"solution may have a singularity there.")
        out.append(y.copy())
    return np.array(out)


# ── lowpass and the rest ──────────────────────────────────────────

def _one_call_filter(kind: str, x, edges, fs, steepness, attenuation):
    """
    Keep a band of ``x``: a linear-phase FIR filter with its delay removed,
    or, when the signal is too short for one, an elliptic filter run both
    ways.
    """
    from scipy import signal
    nyq = fs / 2
    w = np.sort(np.asarray(edges, float)) / nyq
    if np.any(w <= 0) or np.any(w >= 1):
        raise MatlabError(f"{kind}: the passband frequency must lie between 0 "
                          f"and half the sample rate.")
    keep = 1 - np.broadcast_to(steepness, w.shape)
    # How far each edge has before the stopband must begin.
    rising = np.array([kind in ("highpass", "bandpass"),
                       kind == "bandstop"])[:w.size]
    if w.size == 1:
        room = w if rising[0] else 1 - w
        stop = w - keep * room if rising[0] else w + keep * room
    elif kind == "bandpass":
        stop = np.array([w[0] - keep[0] * w[0], w[1] + keep[1] * (1 - w[1])])
    else:
        inside = (w[1] - w[0]) / 2
        stop = np.array([w[0] + keep[0] * inside, w[1] - keep[1] * inside])
    width = float(np.min(np.abs(stop - w)))
    taps, beta = signal.kaiserord(attenuation, width)
    taps += 1 - taps % 2                          # even order: any band type
    shape = {"lowpass": True, "highpass": False, "bandpass": False,
             "bandstop": True}[kind]
    X = _matrix(x)
    row = X.shape[0] == 1
    X = X.T if row else X
    if taps <= X.shape[0] / 2:
        b = signal.firwin(taps, (stop + w) / 2, window=("kaiser", beta),
                          pass_zero=shape)
        half = taps // 2
        padded = np.vstack([X, np.zeros((half, X.shape[1]))])
        Y = signal.lfilter(b, 1.0, padded, axis=0)[half:]
    else:
        order, wn = signal.ellipord(w if w.size > 1 else w[0],
                                    stop if w.size > 1 else stop[0], 0.05,
                                    attenuation / 2)
        sos = signal.ellip(order, 0.05, attenuation / 2, wn, kind,
                           output="sos")
        Y = signal.sosfiltfilt(sos, X, axis=0,
                               padlen=min(X.shape[0] - 1, 3 * order))
    return _out(Y.T if row else Y)


class CompatLibrary:
    """What scripts written for the desktop expect."""

    # ── the caller, the release ─────────────────────────────────

    def f_inputname(self, k):
        """The caller's variable passed as input ``k``, or ''."""
        k = int(_scalar_of(k))
        frame = sys._getframe(1)
        frames = self.rt.frames
        while frame is not None and not (
                frame.f_code.co_filename.startswith("<")
                and frame.f_globals.get("__ml__") is self.rt):
            frame = frame.f_back
        if frame is None or frame.f_code.co_name.startswith("<module"):
            raise MatlabError("inputname must be called from a function.")
        inside, frame = frame.f_code.co_name, frame.f_back
        while frame is not None and frame.f_globals.get("__ml__") \
                is not self.rt:
            frame = frame.f_back
        if frame is None:
            return ""
        where = frame.f_code.co_filename
        maps, typed = self.rt.running
        if where in frames:
            _label, lines, text = frames[where]
        elif where in maps:
            lines, text = maps[where], typed
        else:
            return ""
        at = lines[min(frame.f_lineno, len(lines)) - 1] - 1
        source = text[at]
        while source.split("%")[0].rstrip().endswith("...") \
                and at + 1 < len(text):
            at += 1
            source = source[:source.rindex("...")] + text[at]
        calls = _calls(source, inside.removesuffix("_"))
        if calls and (k < 1 or k > max(map(len, calls))):
            raise MatlabError("Function was called with fewer inputs than "
                              "the argument number.")
        # Two calls on one line cannot be told apart: a name only if they
        # agree on it.
        names = {args[k - 1] if len(args) >= k else "" for args in calls}
        name = names.pop() if len(names) == 1 else ""
        return name if re.fullmatch(r"[A-Za-z]\w*", name) else ""

    def f_isMATLABReleaseOlderThan(self, release, *_):  # noqa: N802
        """Whether ``release`` is later than the one Evans is checked with."""
        return RELEASE < _release(release)

    # ── matrices ────────────────────────────────────────────────

    def f_gallery(self, name, *args):
        """``gallery('tridiag', n)``, ``(n, c, d, e)`` or ``(c, d, e)``."""
        import scipy.sparse as sp

        from .lib_sparse import Sparse
        kind = _as_text(name).lower()
        if kind == "minij":
            k = np.arange(1.0, int(_scalar_of(args[0])) + 1)
            return _out(np.minimum.outer(k, k))
        if kind != "tridiag":
            raise MatlabError(f"Evans's gallery has 'tridiag' and 'minij'; "
                              f"not '{name}'.")
        if len(args) in (1, 4):
            n = int(_scalar_of(args[0]))
            c, d, e = (float(_scalar_of(v)) for v in args[1:]) \
                if len(args) == 4 else (-1.0, 2.0, -1.0)
            c, d, e = np.full(n - 1, c), np.full(n, d), np.full(n - 1, e)
        elif len(args) == 3:
            c, d, e = (_flat(v) for v in args)
            if not c.size == e.size == d.size - 1:
                raise MatlabError("gallery('tridiag', c, d, e): c and e must "
                                  "have one element fewer than d.")
        else:
            raise MatlabError("Not enough input arguments.")
        return Sparse(sp.csc_matrix(sp.diags([c, d, e], [-1, 0, 1])))

    # ── signals ─────────────────────────────────────────────────

    def _one_call(self, kind, x, w, args):
        args = list(args)
        fs = 2.0
        if args and not isinstance(args[0], str):
            fs = float(_scalar_of(args.pop(0)))
        opts = {"steepness": 0.85, "stopbandattenuation": 60.0}
        for name, value in zip(args[::2], args[1::2], strict=False):
            low = str(name).lower()
            if low not in opts:
                raise MatlabError(f"{kind}: Evans takes 'Steepness' and "
                                  f"'StopbandAttenuation'; not '{name}'.")
            opts[low] = value
        edges = _flat(w)
        want = 2 if kind.startswith("band") else 1
        if edges.size != want:
            raise MatlabError(f"{kind}: the passband frequency must have "
                              f"{want} element{'s' * (want > 1)}.")
        return _one_call_filter(kind, x, edges, fs,
                                _flat(opts["steepness"]),
                                float(_scalar_of(opts[
                                    "stopbandattenuation"])))

    def f_lowpass(self, x, wpass, *args):
        return self._one_call("lowpass", x, wpass, args)

    def f_highpass(self, x, wpass, *args):
        return self._one_call("highpass", x, wpass, args)

    def f_bandpass(self, x, wpass, *args):
        return self._one_call("bandpass", x, wpass, args)

    def f_bandstop(self, x, wpass, *args):
        return self._one_call("bandstop", x, wpass, args)

    def f_audioplayer(self, y, fs, *_):
        return AudioPlayer(y, float(_scalar_of(fs)))

    @staticmethod
    def _player(p, who):
        if not isinstance(p, AudioPlayer):
            raise MatlabError(f"{who} needs an audioplayer.")
        return p

    def f_play(self, p, *_):
        import time
        self._player(p, "play")
        self._play(p.data, p.SampleRate)
        p.until = time.monotonic() + p.TotalSamples / p.SampleRate

    def f_playblocking(self, p, *_):
        self.f_play(p)
        self.f_pause(p.TotalSamples / p.SampleRate)

    def f_stop(self, p):
        self._player(p, "stop").until = 0.0
        from . import matlab_runtime as mr
        mr.stop_sound()

    def f_isplaying(self, p):
        return self._player(p, "isplaying").Running == "on"

    # ── probability distributions ───────────────────────────────

    @_nargout
    def f_open(self, name, nargout=0):
        """``open('x.m')`` shows a file in the app; ``S = open('x.mat')``
        loads one."""
        text = _as_text(name)
        path = self._file_to_show(text)
        low = path.lower()
        if low.endswith(".mat"):
            values = self.rt.call(self.rt.lib.f_load, (path,), nargout=1)
            if not nargout:
                self.rt.ns["ans"] = values
            return values if nargout else None
        if low.endswith((".slx", ".mdl")):
            raise MatlabError(f"'{text}' is a Simulink model, which Evans "
                              f"cannot open.")
        if low.endswith(_SHOWN):
            show = getattr(self.rt.host, "open_file", None)
            if show is not None:
                show(path)
            return None
        raise MatlabError(f"open: Evans opens scripts, models of its own and "
                          f"MAT-files, not '{text}'.")

    def f_edit(self, *names):
        """``edit name``: the script or function in the editor."""
        for name in names:
            path = self._file_to_show(_as_text(name))
            if not path.lower().endswith(_SHOWN):
                raise MatlabError(f"edit: '{_as_text(name)}' is not a text "
                                  f"file Evans edits.")
            show = getattr(self.rt.host, "open_file", None)
            if show is not None:
                show(path)

    def _file_to_show(self, text: str) -> str:
        found = self.rt.find_file(text, refresh=True)
        path = found or self.rt.locate(text)
        if not os.path.isfile(path):
            raise MatlabError(f"File '{text}' not found.")
        return path

    def f_retime(self, T, *args):
        """``TT2 = retime(TT1, 'hourly', 'mean')``, ``retime(TT, times,
        method)`` or ``retime(TT, 'regular', method, 'TimeStep', dt)``."""
        from .retime import retime
        return retime(self, T, args)

    def f_cvpartition(self, group, *args):
        """
        ``c = cvpartition(n, 'KFold', k)``, ``'HoldOut', p``, ``'LeaveOut'``. Given the class of each observation in
        place of ``n``, every set has the classes in the same proportions.
        """
        if not args:
            raise MatlabError("cvpartition needs a type: 'KFold', 'HoldOut' "
                              "or 'LeaveOut'.")
        kind = _as_text(args[0]).lower()
        value = args[1] if len(args) > 1 else None
        if len(args) > 2:
            raise MatlabError(f"cvpartition: '{_as_text(args[2])}' is not in "
                              f"Evans.")
        if isinstance(group, (int, float, np.ndarray)) and np.size(group) == 1:
            n, labels = int(_scalar_of(group)), None
        else:
            _, _, labels = self.f_unique(group, nargout=3)
            labels = np.asarray(labels, float).reshape(-1)
            n = labels.size
        if kind == "leaveout":
            return Partition("Leave-one-out", np.arange(1, n + 1).reshape(
                -1, 1), n)
        draw = np.random
        if kind == "kfold":
            k = 10 if value is None else int(_scalar_of(value))
            if not 1 < k <= n:
                raise MatlabError("cvpartition: the number of folds must be "
                                  "from 2 to the number of observations.")
            fold = np.zeros(n)
            order = draw.permutation(n)
            if labels is not None:
                order = order[np.argsort(labels[order], kind="stable")]
            fold[order] = np.arange(n) % k + 1
            return Partition("K-fold", fold.reshape(-1, 1), k)
        if kind == "holdout":
            p = 0.5 if value is None else float(_scalar_of(value))
            if not (0 < p < 1 or p >= 1 and p == int(p) and p < n):
                raise MatlabError("cvpartition: HoldOut must be a fraction "
                                  "between 0 and 1 or a number of "
                                  "observations.")
            size = int(np.floor(n * p + 0.5)) if p < 1 else int(p)
            order = draw.permutation(n)
            if labels is not None:         # evenly through the sorted classes
                order = order[np.argsort(labels[order], kind="stable")]
                order = order[np.floor((np.arange(size) + 0.5) * n / size)
                              .astype(int)] if size else order[:0]
            fold = np.zeros(n)
            fold[order[:size]] = 1
            return Partition("Hold-out", fold.reshape(-1, 1), 1)
        raise MatlabError(f"cvpartition: unknown type '{_as_text(args[0])}'. "
                          f"Use 'KFold', 'HoldOut' or 'LeaveOut'.")

    def f_training(self, c, k=None):
        """The rows of a :func:`cvpartition` to fit with, as logicals."""
        return ~_partition_set(c, k, "training")

    def f_test(self, c, k=None):
        """The rows of a :func:`cvpartition` to check with, as logicals."""
        return _partition_set(c, k, "test")

    def f_makedist(self, name="normal", *args):
        low = _as_text(name).lower()
        if low not in _NAMED:
            raise MatlabError(f"Evans's makedist has "
                              f"{', '.join(k.capitalize() for k in _NAMED)}; "
                              f"not '{name}'.")
        params = dict(_NAMED[low][1])
        known = {k.lower(): k for k in params}
        for k, v in zip(args[::2], args[1::2], strict=False):
            if str(k).lower() not in known:
                raise MatlabError(f"'{k}' is not a parameter of the "
                                  f"{low} distribution. It has "
                                  f"{', '.join(params)}.")
            params[known[str(k).lower()]] = float(_scalar_of(v))
        return Distribution(low, params)

    def f_pdf(self, d, *args):
        dist, (x, *_) = _distribution(d, args)
        fn = dist.pmf if hasattr(dist.dist, "pmf") else dist.pdf
        return _out(np.asarray(fn(_whole(x)), float))

    def f_cdf(self, d, *args):
        dist, (x, *rest) = _distribution(d, args)
        upper = bool(rest) and str(rest[-1]).lower() == "upper"
        return _out(np.asarray((dist.sf if upper else dist.cdf)(_whole(x)),
                               float))

    def f_icdf(self, d, *args):
        dist, (p, *_) = _distribution(d, args)
        return _out(np.asarray(dist.ppf(_whole(p)), float))

    def f_random(self, d, *args):
        if isinstance(d, Distribution):
            dist, size = d.frozen(), args
        else:
            dist, (first, *rest) = _distribution(d, (0.0, *args))
            size = rest
        shape = [int(v) for a in size for v in _flat(a)] or [1]
        shape = shape * 2 if len(shape) == 1 else shape
        return _out(np.asarray(dist.rvs(size=shape), float))

    # ── figures ─────────────────────────────────────────────────

    def f_dataTipTextRow(self, label, value, fmt="auto"):  # noqa: N802
        return Struct(Label=label, Value=value, Format=fmt)

    @_nargout
    def f_rotate3d(self, *args, nargout=0):
        """Evans's 3-D plots always turn with the mouse: nothing to switch."""
        return Struct(Enable="on", RotateStyle="orbit") if nargout else None

    def f_optimplotfval(self, x, values, state="iter", *_):
        """The plot of the best value so far, for ``'PlotFcns'``."""
        best = values.get("fval", np.nan)
        kept = getattr(self, "_fvals", None)
        if kept is None or str(state) == "init":
            kept = self._fvals = []
            if str(state) == "init":
                return False
        if str(state) == "iter":
            kept.append((float(_scalar_of(values.get("iteration", len(kept)))),
                         float(_scalar_of(best))))
        if str(state) == "done" and kept:
            a = np.array(kept)
            self.f_plot(a[:, 0], a[:, 1], Str("kd"), "MarkerFaceColor",
                        np.array([1.0, 0.0, 1.0]))
            self.f_title(f"Current Function Value: {a[-1, 1]:g}")
            self.f_xlabel("Iteration")
            self.f_ylabel("Function value")
        return False

    # ── partial differential equations ──────────────────────────

    def f_pdepe(self, m, pdefun, icfun, bcfun, xmesh, tspan, options=None,
                *extra):
        """
        ``c u_t = x^-m d/dx(x^m f) + s`` in one space dimension: the mesh
        points become ordinary differential equations (Skeel and Berzins's
        second-order scheme) and the boundary conditions algebraic ones.
        """
        m = int(_scalar_of(m))
        x, times = _flat(xmesh).astype(float), _flat(tspan).astype(float)
        if m not in (0, 1, 2):
            raise MatlabError("pdepe: M must be 0, 1 or 2.")
        if x.size < 3 or np.any(np.diff(x) <= 0):
            raise MatlabError("pdepe: XMESH must be strictly increasing with "
                              "at least three points.")
        if times.size < 3 or np.any(np.diff(times) <= 0):
            raise MatlabError("pdepe: TSPAN must be strictly increasing with "
                              "at least three points.")
        if m > 0 and x[0] < 0:
            raise MatlabError("pdepe: XMESH must not be negative when M is 1 "
                              "or 2.")
        call = self.rt.call
        pdefun, icfun, bcfun = (self._handle_of(f)
                                for f in (pdefun, icfun, bcfun))

        def vector(v):
            return _flat(v).astype(float)

        start = np.array([vector(call(icfun, (float(p), *extra), nargout=1))
                          for p in x])
        n, k = start.shape
        mid = (x[1:] + x[:-1]) / 2
        h = np.diff(x)
        singular = m > 0 and x[0] == 0

        def column(v):
            return float(v[0]) if k == 1 else v.reshape(-1, 1)

        def coefficients(p, t, u, du):
            got = call(pdefun, (float(p), float(t), column(u), column(du),
                                *extra), nargout=3)
            return [np.broadcast_to(vector(g), (k,)) for g in got]

        cache: dict = {}

        def parts(t, y):
            key = (float(t), y.tobytes())
            if key in cache:
                return cache[key]
            U = y.reshape(n, k)
            slope = np.diff(U, axis=0) / h[:, None]
            C, F, S = (np.array(z) for z in zip(*(
                coefficients(mid[j], t, (U[j] + U[j + 1]) / 2, slope[j])
                for j in range(n - 1)), strict=True))
            # Each cell's half on either side of its midpoint.
            left = (mid ** (m + 1) - x[:-1] ** (m + 1)) / (m + 1)
            right = (x[1:] ** (m + 1) - mid ** (m + 1)) / (m + 1)
            flux = mid[:, None] ** m * F
            M, R = np.zeros((n, k)), np.zeros((n, k))
            M[:-1] += C * left[:, None]
            M[1:] += C * right[:, None]
            R[:-1] += flux + S * left[:, None]
            R[1:] += -flux + S * right[:, None]
            pl, ql, pr, qr = (np.broadcast_to(vector(g), (k,)) for g in call(
                bcfun, (float(x[0]), column(U[0]), float(x[-1]),
                        column(U[-1]), float(t), *extra), nargout=4))
            for end, p, q, sign in ((0, pl, ql, 1.0), (-1, pr, qr, -1.0)):
                if end == 0 and singular:
                    continue                      # no flux through x = 0
                free = q != 0
                # The boundary's flux from p + q f = 0, or u held by p = 0.
                R[end, free] += sign * x[end] ** m * p[free] / q[free]
                M[end, ~free] = 0.0
                R[end, ~free] = p[~free]
            if len(cache) > 4 * n * k:
                cache.clear()
            moves = M != 0
            R[moves] /= M[moves]
            cache[key] = R.reshape(-1), moves.reshape(-1).astype(float)
            return cache[key]

        rtol = float(_scalar_of(self._option(options, "RelTol", 1e-3)))
        atol = _scalar_of(self._option(options, "AbsTol", 1e-6))
        got = _dae(parts, start.reshape(-1), times, rtol, float(atol))
        got = got.reshape(times.size, n, k)
        return _out(got[:, :, 0] if k == 1 else got)

    def _handle_of(self, f):
        from .matlab_runtime import _function_arg
        return _function_arg(self.rt, f)
