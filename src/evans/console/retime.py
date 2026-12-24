"""
``retime``: a timetable at other times.
=======================================
Values are carried over from the nearest, previous or next row, interpolated,
or gathered in the interval each new time starts (``'mean'``, ``'sum'``, ...).
"""

from __future__ import annotations

import numpy as np

from .lib_dates import Datetime, Duration
from .matlab_runtime import MatlabError, _as_text, _scalar_of
from .tables import Timetable, col_take

_SECONDS = {"secondly": 1, "minutely": 60, "hourly": 3600, "daily": 86400}
_MONTHS = {"monthly": 1, "quarterly": 3, "yearly": 12}
_GATHER = {
    "mean": np.mean, "sum": np.sum, "min": np.min, "max": np.max,
    "median": np.median, "count": lambda v: float(np.size(v)),
    "firstvalue": lambda v: v[0], "lastvalue": lambda v: v[-1],
    "prod": np.prod, "mode": lambda v: min(
        zip(*np.unique(v, return_counts=True), strict=True),
        key=lambda pair: (-pair[1], pair[0]))[0],
}
#: What an interval without rows gets.
_EMPTY = {"sum": 0.0, "count": 0.0, "prod": 1.0}
_FILL = ("fillwithmissing", "fillwithconstant", "nearest", "previous", "next",
         "linear", "spline", "pchip")


def _seconds(time) -> np.ndarray:
    """Row times in seconds: since 1970 for datetimes."""
    if isinstance(time, Datetime):
        return ((time.datenum() - 719529.0) * 86400.0).reshape(-1)
    return np.asarray(time.a, float).reshape(-1)


def _times(seconds, like):
    if isinstance(like, Datetime):
        us = np.round(np.asarray(seconds) * 1e6).astype("int64")
        out = Datetime(us.astype("datetime64[us]").reshape(-1, 1))
    else:
        out = Duration(np.asarray(seconds, float).reshape(-1, 1))
    if like.fmt:
        out.fmt = like.fmt
    return out


def _grid(t: np.ndarray, step: float, reach: bool) -> np.ndarray:
    """The multiples of ``step`` from before the first time; to after the
    last one with ``reach``, else to before it."""
    first = np.floor(t.min() / step + 1e-9)
    last = np.ceil(t.max() / step - 1e-9) if reach else np.floor(
        t.max() / step + 1e-9)
    if last - first > 1e8:
        raise MatlabError("retime: the time step gives too many rows.")
    return np.arange(first, last + 1) * step


def _months(t: np.ndarray, months: int, reach: bool) -> np.ndarray:
    ends = (np.array([t.min(), t.max()]) * 1e6).astype("int64").astype(
        "datetime64[us]").astype("datetime64[M]").astype(int)
    first, last = ends // months * months
    if reach:
        last += months
    return np.arange(first, last + 1, months).astype("datetime64[M]").astype(
        "datetime64[us]").astype("int64") / 1e6


def _options(args) -> tuple[list, dict]:
    names = {"timestep", "samplerate", "constant", "endvalues",
             "includededge"}
    for k, a in enumerate(args):
        if isinstance(a, str) and a.lower() in names:
            return list(args[:k]), {
                _as_text(n).lower(): v
                for n, v in zip(args[k::2], args[k + 1::2], strict=False)}
    return list(args), {}


def retime(lib, T, args):
    if not isinstance(T, Timetable):
        raise MatlabError("retime needs a timetable.")
    args, opts = _options(args)
    if "endvalues" in opts or "includededge" in opts:
        raise MatlabError("retime: 'EndValues' and 'IncludedEdge' are not in "
                          "Evans.")
    if not args:
        raise MatlabError("retime needs the new times.")
    method = _as_text(args[1]).lower() if len(args) > 1 and isinstance(
        args[1], str) else "mean" if len(args) > 1 else "fillwithmissing"
    if method not in _GATHER and method not in _FILL:
        raise MatlabError(f"retime: unknown method '{args[1]}'.")
    if not T.height:
        raise MatlabError("retime: the timetable has no rows.")
    t = _seconds(T.time)
    if not np.all(np.isfinite(t)):
        raise MatlabError("retime: the row times must not be missing.")
    order = np.argsort(t, kind="stable")
    t = t[order]
    gathers = method in _GATHER
    new = _new_times(args[0], opts, t, T.time, not gathers)
    if gathers:
        if isinstance(args[0], str):
            starts = new
        else:                                  # the last time only closes
            starts = new[:-1] if new.size > 1 else new
        inside = np.searchsorted(starts, t + 1e-9, side="right") - 1
        if not isinstance(args[0], str):
            inside = np.where(t > new[-1] + 1e-9, -1, inside)
        data = [_gather(c, order, inside, starts.size, method, name)
                for name, c in zip(T.columns, T._data, strict=True)]
        new = starts
    else:
        if np.any(np.diff(t) == 0):
            raise MatlabError("retime: the row times must be unique for "
                              f"'{method}'.")
        data = [_carry(c, order, t, new, method, opts, name)
                for name, c in zip(T.columns, T._data, strict=True)]
    out = Timetable(T.columns, data, _times(new, T.time), T.time_name,
                    T._descriptions)
    out.units = T.units
    return out


def _new_times(spec, opts, t, like, reach: bool) -> np.ndarray:
    if not isinstance(spec, str):
        if type(spec) is not type(like):
            raise MatlabError("retime: the new times must be of the same "
                              "kind as the row times.")
        new = _seconds(spec)
        if np.any(np.diff(new) <= 0):
            raise MatlabError("retime: the new times must increase.")
        return new
    word = spec.lower()
    if word in _SECONDS:
        return _grid(t, _SECONDS[word], reach)
    if word == "weekly" and isinstance(like, Datetime):
        return _grid(t + 4 * 86400, 7 * 86400, reach) - 4 * 86400   # Sundays
    if word in _MONTHS and isinstance(like, Datetime):
        return _months(t, _MONTHS[word], reach)
    if word != "regular":
        raise MatlabError(f"retime: unknown time step '{spec}'.")
    if "samplerate" in opts:
        step = 1.0 / float(_scalar_of(opts["samplerate"]))
    elif isinstance(opts.get("timestep"), Duration):
        step = float(opts["timestep"].a.flat[0])
    else:
        raise MatlabError("retime: 'regular' needs 'TimeStep' with a "
                          "duration, or 'SampleRate'.")
    if not step > 0:
        raise MatlabError("retime: the time step must be positive.")
    return _grid(t, step, reach)


def _numeric(col, name: str, method: str) -> np.ndarray:
    if not isinstance(col, np.ndarray):
        raise MatlabError(f"retime: '{method}' needs numbers, which the "
                          f"variable '{name}' does not hold.")
    return col.astype(float)


def _gather(col, order, inside, n: int, method: str, name: str):
    v = _numeric(col, name, method)[order]
    out = np.full((n, *v.shape[1:]), _EMPTY.get(method, np.nan))
    for k in np.unique(inside[inside >= 0]):
        rows = v[inside == k]
        out[k] = _GATHER[method](rows) if v.ndim == 1 else [
            _GATHER[method](c) for c in rows.T]
    return out


def _carry(col, order, t, new, method: str, opts, name: str):
    near = 1e-9 * max(1.0, float(np.abs(t).max()) * 1e-6)
    after = np.clip(np.searchsorted(t, new - near), 0, t.size - 1)
    before = np.clip(np.searchsorted(t, new + near, side="right") - 1, 0,
                     t.size - 1)
    if method == "nearest":
        pick = np.where(new - t[before] < t[after] - new, before, after)
        return col_take(col, order[pick].tolist())
    if method in ("previous", "next", "fillwithmissing", "fillwithconstant"):
        pick = after if method == "next" else before
        missing = {"next": t[pick] < new - near,
                   "previous": t[pick] > new + near}.get(
                       method, np.abs(t[pick] - new) > near)
        if not missing.any():
            return col_take(col, order[pick].tolist())
        out = _numeric(col, name, method)[order][pick]
        out[missing] = float(_scalar_of(opts.get("constant", 0.0))) \
            if method == "fillwithconstant" else np.nan
        return out
    v = _numeric(col, name, method)[order]
    if t.size < 2:
        raise MatlabError(f"retime: '{method}' needs at least two rows.")
    from scipy import interpolate
    if method == "spline":
        fit = interpolate.CubicSpline(t, v) if t.size > 3 else \
            interpolate.make_interp_spline(t, v, k=t.size - 1)
    elif method == "pchip":
        fit = interpolate.PchipInterpolator(t, v)
    else:
        fit = interpolate.interp1d(t, v, axis=0, fill_value="extrapolate")
    return np.asarray(fit(new), float)
