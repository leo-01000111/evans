"""
MATLAB's own classes inside a ``.mat`` file: table, timetable, string, datetime,
duration, categorical and containers.Map.

A variable of such a class holds only a reference. The values are in a hidden
part of the file (its "subsystem"): one cell array whose first cell is an index
of names, classes and objects, and whose other cells are property values. Both
file versions store the same cells, so :class:`Objects` serves both; the caller
gives it the index and a function that reads a cell.
"""

from __future__ import annotations

import math

import numpy as np

from .matlab_runtime import (
    Cell,
    MapObject,
    MatlabError,
    Missing,
    Str,
    StrArray,
    Struct,
    _as_array,
    _scalar_of,
    _shaped,
)

MAGIC = 0xDD000000
_MISSING = 0xFFFFFFFFFFFFFFFF


class Unsupported(Exception):
    """A class Evans cannot rebuild; its name is the argument."""


def is_reference(a) -> bool:
    """Whether raw ``uint32`` numbers from a file point at an object."""
    if not isinstance(a, np.ndarray) or a.dtype != np.uint32 or a.size < 5:
        return False
    return int(a.reshape(-1, order="F")[0]) == MAGIC


class Objects:
    """The objects of one file."""

    def __init__(self, index: bytes, heap) -> None:
        self._heap = heap
        self._ints = np.frombuffer(index[:len(index) // 4 * 4], "<u4")
        count = int(self._ints[1])
        self._at = [int(v) for v in self._ints[2:8]]
        self._names = [n.decode("utf-8", "replace") for n in
                       index[40:self._at[0]].split(b"\0")[:count]]

    def _region(self, k: int) -> np.ndarray:
        return self._ints[self._at[k] // 4:self._at[k + 1] // 4]

    def class_name(self, ref) -> str:
        k = 4 * int(np.asarray(ref).reshape(-1, order="F")[-1])
        space, name = (int(v) for v in self._region(0)[k:k + 2])
        text = self._names[name - 1]
        return f"{self._names[space - 1]}.{text}" if space else text

    def get(self, ref):
        """The value a reference points at."""
        flat = np.asarray(ref).reshape(-1, order="F")
        cls = self.class_name(flat)
        dims = int(flat[1])
        ids = flat[2 + dims:-1]
        make = _MAKERS.get(cls)
        if make is None or len(ids) != 1:
            raise Unsupported(cls)
        try:
            return make(self._properties(int(ids[0])))
        except (Unsupported, MatlabError, KeyError, ValueError, IndexError,
                TypeError, AttributeError) as exc:
            raise Unsupported(cls) from exc

    def _properties(self, number: int) -> dict:
        saved, normal = (int(v) for v in
                         self._region(2)[6 * number + 3:6 * number + 5])
        block = self._region(1) if saved else self._region(3)
        at = 0
        for _ in range(saved or normal):
            at += 1 + 3 * int(block[at])
            at += at % 2                          # padded to eight bytes
        out = {}
        for k in range(int(block[at])):
            name, kind, value = (int(v) for v in
                                 block[at + 1 + 3 * k:at + 4 + 3 * k])
            out[self._names[name - 1]] = (
                self._names[value - 1] if kind == 0 else
                self._heap(value + 2) if kind == 1 else bool(value))
        return out


# ── each class ────────────────────────────────────────────────────

def _string(p):
    a = np.atleast_1d(np.asarray(p["any"]))
    if a.dtype != np.uint64:
        raise Unsupported("string")
    a = a.reshape(-1, order="F")
    nd = int(a[1])
    dims = tuple(int(d) for d in a[2:2 + nd])
    n = math.prod(dims)
    lengths = [int(v) for v in a[2 + nd:2 + nd + n]]
    text = a[2 + nd + n:].astype("<u8").tobytes().decode("utf-16-le",
                                                         "surrogatepass")
    items, at = [], 0
    for length in lengths:
        if length == _MISSING:
            items.append(Missing())
            continue
        items.append(Str(text[at:at + length]))
        at += length
    return items[0] if n == 1 else _shaped(StrArray(items), dims)


def _matrix(value, dtype) -> np.ndarray:
    a = np.asarray(_as_array(value), dtype=dtype)
    return a.reshape(-1, 1) if a.ndim < 2 else a


def _format(value) -> str | None:
    return str(value) if isinstance(value, str) and value else None


def _datetime(p):
    from .lib_dates import _NAT, Datetime, format_one
    ms = _matrix(p["data"], complex).real         # the rest is below 1 ps
    known = np.isfinite(ms)
    out = np.full(ms.shape, _NAT)
    out[known] = np.round(ms[known] * 1000).astype(np.int64).astype(
        "datetime64[us]")
    zone = _format(p.get("tz"))
    if zone and zone != "UTC":
        out = _local(out, zone)
    fmt = _format(p.get("fmt"))
    try:
        if fmt:
            format_one(np.datetime64("2020-01-01", "us").item(), fmt)
    except MatlabError:
        fmt = None
    return Datetime(out, fmt)


def _local(times, zone: str):
    """UTC times as the clock shows them in ``zone``: Evans has no zones."""
    import datetime as dt
    import zoneinfo
    try:
        tz = zoneinfo.ZoneInfo(zone)
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        raise Unsupported("datetime") from None
    out = times.copy()
    for at in np.ndindex(times.shape):
        if not np.isnat(times[at]):
            t = times[at].item().replace(tzinfo=dt.UTC).astimezone(tz)
            out[at] = np.datetime64(t.replace(tzinfo=None), "us")
    return out


def _duration(p):
    from .lib_dates import Duration
    fmt = _format(p.get("fmt"))
    try:
        fmt = Duration._check_format(fmt) if fmt else None
    except MatlabError:
        fmt = None
    return Duration(_matrix(p["millis"], float) / 1000, fmt)


def _categorical(p):
    from .lib_categorical import Categorical
    names = p["categoryNames"]
    names = [names] if isinstance(names, str) else list(names)
    return Categorical(_matrix(p["codes"], np.int64),
                       (tuple(str(n) for n in names),
                        bool(_scalar_of(p.get("isOrdinal", False)))))


def _texts(value) -> list[str]:
    if isinstance(value, str):
        return [str(value)] if value else []
    return [str(v) for v in value] if isinstance(value, Cell) else []


def _set_in(s, name: str) -> bool:
    """
    Whether a flag is on: a table with names such as "Q=0" is saved with
    valid ones, the real ones beside them.
    """
    value = s.get(name, False)
    return isinstance(value, (bool, int, float, np.generic, np.ndarray)) \
        and bool(np.any(value))


def _columns(data):
    from .tables import to_col
    return [to_col(v, k + 1) for k, v in enumerate(data)]


def _table(p):
    from .tables import ColumnTable
    extra = p.get("props")
    extra = extra if isinstance(extra, Struct) else {}
    names = _texts(p["varnames"])
    if _set_in(extra, "useVariableNamesOriginal"):
        names = _texts(extra.get("VariableNamesOriginal")) or names
    t = ColumnTable(names, _columns(p["data"]),
                    _texts(extra.get("VariableDescriptions")) or None,
                    height=int(_scalar_of(p["nrows"])),
                    row_names=_texts(p.get("rownames")) or None)
    t.units = _texts(extra.get("VariableUnits")) or None
    if isinstance(extra.get("Description"), str):
        t.description = str(extra["Description"])
    return t


def _timetable(p):
    from .lib_dates import Datetime, Duration
    from .tables import Timetable
    s = p["any"]
    time = s["rowTimes"]
    if isinstance(time, Struct):                  # evenly spaced times
        n = np.arange(int(_scalar_of(s["numRows"])), dtype=float)
        step = time.get("stepSize")
        if not isinstance(step, Duration):
            step = Duration(np.array([[1 / float(_scalar_of(
                time["sampleRate"]))]]))
        time = time["origin"] + Duration(n.reshape(-1, 1)
                                         * float(step.a.flat[0]))
    if not isinstance(time, (Datetime, Duration)):
        raise Unsupported("timetable")
    dims = _texts(s.get("dimNames"))
    if _set_in(s, "useDimNamesOrig"):
        dims = _texts(s.get("dimNamesOrig")) or dims
    names = _texts(s["varNames"])
    if _set_in(s, "useVarNamesOrig"):
        names = _texts(s.get("varNamesOrig")) or names
    t = Timetable(names, _columns(s["data"]), time,
                  dims[0] if dims else "Time",
                  _texts(s.get("varDescriptions")) or None)
    t.units = _texts(s.get("varUnits")) or None
    return t


def _map(p):
    s = p["serialization"]
    out = MapObject(str(s["keyType"]), str(s["valueType"]))
    keys, values = s["keys"], s["values"]
    keys = list(keys) if isinstance(keys, Cell) else [keys]
    values = list(values) if isinstance(values, Cell) else [values]
    for k, v in zip(keys, values, strict=True):
        out.data[out.key(k)] = v
    return out


_MAKERS = {
    "string": _string, "datetime": _datetime, "duration": _duration,
    "categorical": _categorical, "table": _table, "timetable": _timetable,
    "containers.Map": _map,
}
