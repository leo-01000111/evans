"""
Axes of dates and of durations.
===============================
``plot(t, y)`` with a datetime or a duration ``t`` draws numbers: days since
1970 for a datetime, and seconds (or the unit the duration is shown in) for a
duration. The axes' ``extra["xtime"]`` keeps the :class:`TimeScale` that turns
them back, for the tick labels and for ``xlim``, ``XData`` and the rest.
"""

from __future__ import annotations

import datetime as _dt
import math

import numpy as np

from .lib_dates import _UNITS, Datetime, Duration, _Vec, format_one
from .matlab_runtime import MatlabError

_DAY = 86400.0
#: Steps between ticks, in seconds, up to two weeks.
_STEPS = (1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200,
          10800, 21600, 43200, _DAY, 2 * _DAY, 4 * _DAY, 7 * _DAY,
          14 * _DAY)
_MONTHS = (1, 2, 3, 6, 12)


def _decimal_step(width: float) -> float:
    """1, 2 or 5 times a power of ten, no less than ``width``."""
    power = 10.0 ** math.floor(math.log10(width))
    return next(k * power for k in (1, 2, 5, 10) if k * power >= width * (
        1 - 1e-9))


def _multiples(lo: float, hi: float, step: float) -> list[float]:
    first = math.ceil(lo / step - 1e-9)
    return [k * step for k in range(first, int(math.floor(
        hi / step + 1e-9)) + 1)]


class TimeScale:
    """How the numbers along one axis stand for times."""

    def __init__(self, like: _Vec) -> None:
        self.dates = isinstance(like, Datetime)
        self.fmt = like.fmt if self.dates else like.fmt or "hh:mm:ss"
        self.unit = _DAY if self.dates else _UNITS.get(
            self.fmt, ("", 1.0))[1]

    def numbers(self, value) -> np.ndarray:
        """Where a datetime or duration is drawn on this axis."""
        if isinstance(value, Datetime) != self.dates:
            raise MatlabError("The axes show " + (
                "datetimes" if self.dates else "durations") + "; plot the "
                "same kind of values, or make new axes.")
        if self.dates:
            return value.datenum() - 719529.0
        return np.asarray(value.a, float) / self.unit

    def values(self, numbers):
        """The datetime or duration of positions along the axis."""
        a = np.atleast_2d(np.asarray(numbers, float))
        if not self.dates:
            out = Duration(a * self.unit)
        else:
            bad = ~np.isfinite(a)
            us = np.round(np.where(bad, 0, a) * _DAY * 1e6).astype("int64")
            t = us.astype("datetime64[us]")
            t[bad] = np.datetime64("NaT")
            out = Datetime(t)
        if self.fmt:
            out.fmt = self.fmt
        return out

    # ── ticks ───────────────────────────────────────────────────

    def ticks(self, lo: float, hi: float, count: int = 6) -> list[float]:
        """Round times between two positions, about ``count`` of them."""
        if not (math.isfinite(lo) and math.isfinite(hi) and hi > lo):
            return []
        width = (hi - lo) * self.unit / max(count, 1)       # in seconds
        if self.dates and width > 14 * _DAY:
            return self._calendar(lo, hi, width / _DAY)
        if not self.dates and self.fmt in _UNITS:
            return _multiples(lo, hi, _decimal_step((hi - lo) / count))
        if width < 1 or width > _STEPS[-1]:
            step = _decimal_step(width)
        else:
            step = next(s for s in _STEPS if s >= width)
        return _multiples(lo, hi, step / self.unit)

    @staticmethod
    def _calendar(lo: float, hi: float, days: float) -> list[float]:
        """The first of a month or of a year, every so many of them."""
        months = next((m for m in _MONTHS if m * 30.4 >= days * 0.99), None)
        if months is None:
            months = 12 * max(1, int(_decimal_step(days / 365.25)))
        epoch = _dt.date(1970, 1, 1)
        try:
            at = epoch + _dt.timedelta(days=math.floor(lo))
            end = epoch + _dt.timedelta(days=math.floor(hi))
        except OverflowError:
            return []
        k = (at.year * 12 + at.month - 1) // months * months
        out = []
        while k <= end.year * 12 + end.month - 1 and k < 9999 * 12:
            if k >= 12:
                n = float((_dt.date(k // 12, k % 12 + 1, 1) - epoch).days)
                if lo <= n <= hi:
                    out.append(n)
            k += months
        return out

    def labels(self, ticks) -> list[str]:
        """What to write at each tick. The first one of an axis of days or
        hours also says which year or day it is."""
        ticks = [float(t) for t in ticks]
        if not ticks:
            return []
        if not self.dates:
            shown = self.values(ticks)
            return [shown._text(v) for v in shown.a.reshape(-1)]
        times = [v.astype("datetime64[us]").astype(_dt.datetime)
                 for v in self.values(ticks).a.reshape(-1)]
        if self.fmt:
            return [format_one(t, self.fmt) for t in times]
        whole = all(t.time() == _dt.time() for t in times)
        first = ""
        if whole and all(t.day == 1 and t.month == 1 for t in times):
            fmt = "uuuu"
        elif whole and all(t.day == 1 for t in times):
            fmt = "MMM uuuu"
        elif whole:
            fmt, first = "MMM dd", "MMM dd, uuuu"
        elif all(t.second == t.microsecond == 0 for t in times):
            fmt, first = "HH:mm", "MMM dd, HH:mm"
        elif all(t.microsecond == 0 for t in times):
            fmt, first = "HH:mm:ss", "MMM dd, HH:mm:ss"
        else:
            fmt = "HH:mm:ss.SSS"
        return [format_one(t, first if first and i == 0 else fmt)
                for i, t in enumerate(times)]

    def label(self, position: float) -> str:
        """One position, in full."""
        v = self.values(position)
        return v._text(v.a.flat[0])


# ── from a plot call's arguments to numbers ───────────────────────

#: Functions whose lone data argument goes along x.
_ALONG_X = frozenset({"xline", "xlim", "xticks"})


def is_time(value) -> bool:
    return isinstance(value, (Datetime, Duration))


def plain_arguments(name: str, args: tuple, held: dict) -> tuple[tuple, dict]:
    """
    A plot call's arguments with its times as numbers, and the scale of each
    axis that has them. ``held`` is the axes' scales when they are kept.
    """
    scales = dict(held)
    out, run = list(args), 0
    for k, a in enumerate(args):
        if isinstance(a, str) or not (is_time(a) or isinstance(
                a, (np.ndarray, float, int))):
            run = 0
            continue
        if is_time(a):
            before = args[k - 1] if k and isinstance(args[k - 1], str) else ""
            named = before.lower() in ("xdata", "ydata")
            follows = k + 1 < len(args) and (
                is_time(args[k + 1]) or isinstance(
                    args[k + 1], (np.ndarray, float, int)))
            if named:
                axis = before[0].lower()
            elif run == 0:
                axis = "x" if follows or name in _ALONG_X else "y"
            elif run == 1:
                axis = "y"
            else:
                raise MatlabError(f"{name}: a datetime or duration can only "
                                  f"be along x or y.")
            if axis not in scales:
                scales[axis] = TimeScale(a)
            v = scales[axis].numbers(a)
            out[k] = float(v.flat[0]) if v.size == 1 else v
        run += 1
    return tuple(out), scales
