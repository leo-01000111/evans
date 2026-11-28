"""
The MATLAB reference corpus: Evans against MATLAB R2023a's own answers.

``tools/matlab_reference/evans_reference.m`` ran 496 one-line probes in MATLAB
R2023a Update 2 (2026-11-13) and saved, for each, the class, size and value of
``out`` (or the error it raised) in ``evans_reference.mat``. That file comes
from an academic licence and stays out of git, so these tests skip without it
(as in CI). They look for it at its usual place in the repository, or where the
``EVANS_REFERENCE_MAT`` environment variable points.

Each probe runs in a fresh :class:`Interpreter`. Its class and size are
compared, and its value after the same conversion the recorder applied
(``plain`` in ``evans_reference.m``: strings become cellstr, datetimes text,
durations seconds, tables a struct, function handles their text). A probe
that errored in MATLAB must error in Evans; the message is not compared.

``KNOWN`` lists the probes that still differ, each with its reason. It may
only shrink: a listed probe that starts matching fails
``test_known_differences_still_differ`` until it is taken off the list.
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pytest

from evans.console import Interpreter, set_figure_sink
from evans.console.figures import recording_sink
from evans.console.matlab_runtime import (
    Cell,
    CharMatrix,
    Str,
    StrArray,
    Struct,
    StructArray,
)

REPO = Path(__file__).resolve().parents[2]
DEFAULT = REPO / "tools" / "matlab_reference" / "evans_reference.mat"


def reference_path() -> Path:
    return Path(os.environ.get("EVANS_REFERENCE_MAT") or DEFAULT)


#: Relative tolerance of a value; MATLAB and Evans reach many answers by
#: different routes (LAPACK calls, solvers), so not bit for bit.
RTOL, ATOL = 1e-6, 1e-10

#: MATLAB's own answer is approximate here (0.01–1.2 %): ``ode45`` (378),
#: ``margin`` (418, 419: Evans's gain margin is the exact 8, MATLAB's
#: 8.0011) and ``stepinfo`` (422, read off a sampled response; its peak time
#: is 1.1 % off).
LOOSE = {378: 2e-2, 418: 2e-2, 419: 2e-2, 422: 2e-2}

_MISSING = "MATLAB answers, Evans errors: missing function"
_SIGNATURE = "MATLAB answers, Evans errors: a signature MATLAB accepts"
_RERECORD = ("waiting to be re-recorded: MOSEK on that computer's path "
             "answered instead of MATLAB's own solver")

#: The probes that still differ, with why (2026-11-28). Only ever remove
#: entries: each is open in docs/ROADMAP.md, Phase 6.
KNOWN: dict[int, str] = {
    66: f"{_MISSING} typecast",
    95: "MATLAB answers, Evans errors: [r, c] = find(...) (missing output)",
    125: "MATLAB answers, Evans errors: [u, i, j] = unique(...) "
         "(missing outputs)",
    133: f"{_MISSING} rot90",
    161: f"{_MISSING} xor",
    164: f"{_MISSING} complex",
    170: f"{_MISSING} ismatrix",
    224: f"{_MISSING} strtok",
    285: f"{_SIGNATURE}: s(2).x = 1 on struct()",
    293: f"{_MISSING} setdiff",
    294: f"{_MISSING} intersect",
    295: f"{_MISSING} union",
    333: f"{_SIGNATURE}: zeros(2, 'logical')",
    399: f"{_MISSING} normest",
    420: "SILENT WRONG ANSWER: bode's mag/phase are 1×N, not 1×1×N, so "
         "squeeze(mag)' is N×1 instead of 1×N",
    421: "SILENT WRONG ANSWER: bode's mag/phase shape, as 420",
    428: f"{_SIGNATURE}: ss2tf(A, B, C, D)",
    429: f"{_SIGNATURE}: tf2ss(num, den)",
    430: f"{_SIGNATURE}: lqr(A, B, Q, R)",
    445: "MATLAB answers, Evans errors: time delays ('InputDelay')",
    448: f"{_MISSING} covar",
    451: f"{_SIGNATURE}: allmargin's field names (GainMargin, ...)",
    453: "MATLAB answers, Evans errors: time delays ('OutputDelay')",
    472: f"{_RERECORD} (linprog)",
    476: f"{_RERECORD} (quadprog errored there)",
    477: f"{_RERECORD} (intlinprog errored there)",
    490: f"{_SIGNATURE}: weekday of a datenum",
    496: f"{_MISSING} categorical",
}


# ──────────────────────────────────────────────────────────────
#  One normal form for both sides
#    ("num", shape, values)  numbers and logicals, values column by column
#    ("char", rows)          char arrays, one string per row
#    ("cell", shape, items)  cells, items column by column
#    ("struct", shape, fields, records)
#    ("obj", name)           anything else (compared by class alone)
# ──────────────────────────────────────────────────────────────

_NUMERIC = {"double": np.float64, "single": np.float32, "logical": np.bool_,
            "int8": np.int8, "uint8": np.uint8, "int16": np.int16,
            "uint16": np.uint16, "int32": np.int32, "uint32": np.uint32,
            "int64": np.int64, "uint64": np.uint64}

#: MATLAB classes the recorder turned into plain data, and the same
#: conversion in MATLAB for Evans to run (``plain`` in evans_reference.m).
#: A string comes back as a cellstr from :func:`from_evans`, so the
#: recorder's ``cellstr(string(...))`` is ``string(...)`` here. A datetime
#: is formatted by :func:`from_evans` itself: Evans's ``string(d, fmt)``
#: ignores the format.
_CONVERT = {
    "datetime": "p__ = out;",
    "duration": "p__ = seconds(out);",
    "calendarDuration": "p__ = string(out);",
    "categorical": "p__ = string(out);",
    "function_handle": "p__ = func2str(out);",
    "containers.Map": ("p__ = struct('keys', {keys(out)}, "
                       "'values', {values(out)});"),
    "table": ("p__ = struct('VariableNames', {out.Properties.VariableNames},"
              " 'Data', {table2cell(out)});"),
    "timetable": ("p__ = struct('VariableNames', "
                  "{out.Properties.VariableNames}, 'Data', {table2cell(out)});"),
}

_PLAIN = set(_NUMERIC) | {"char", "cell", "struct", "string"} | set(_CONVERT)


def _shape(shape) -> tuple:
    shape = tuple(int(n) for n in shape)
    if len(shape) < 2:
        shape = (1,) * (2 - len(shape)) + shape
    while len(shape) > 2 and shape[-1] == 1:
        shape = shape[:-1]
    return shape


def _num(a: np.ndarray, shape=None):
    a = np.asarray(a)
    return ("num", _shape(a.shape if shape is None else shape),
            a.reshape(-1, order="F").astype(complex))


def _char(rows):
    rows = tuple(str(r) for r in rows)
    return ("char", () if all(r == "" for r in rows) else rows)


def from_mat(v, cls: str | None = None):
    """A value as ``scipy.io.loadmat`` read it from the recording."""
    if hasattr(v, "toarray"):                       # sparse
        v = v.toarray()
    v = np.asarray(v)
    if v.dtype.kind == "U":
        return _char(v.reshape(-1))
    if v.dtype.names:
        names = tuple(v.dtype.names)
        records = tuple(tuple(from_mat(r[n]) for n in names)
                        for r in v.reshape(-1, order="F"))
        return ("struct", _shape(v.shape), names, records)
    if v.dtype == object:
        return ("cell", _shape(v.shape),
                tuple(from_mat(e) for e in v.reshape(-1, order="F")))
    if cls in _NUMERIC:
        # MATLAB saves a whole-number double as the smallest integer type
        # that holds it; the class it had is the recorded one.
        v = v.astype(_NUMERIC[cls]) if v.dtype.kind != "c" else v
    return _num(v)


def from_evans(x):
    """A value from an Evans workspace, in the recorder's plain form."""
    if isinstance(x, Str):                          # string → cellstr
        return ("cell", (1, 1), (_char([x]),))
    if isinstance(x, StrArray):
        return ("cell", _shape(x.nd or x.dims), tuple(_char([s]) for s in x))
    if isinstance(x, str):
        return _char([x])
    if isinstance(x, CharMatrix):
        return _char(x.rows)
    if isinstance(x, Struct):
        names = tuple(x)
        return ("struct", (1, 1), names,
                (tuple(from_evans(x[n]) for n in names),))
    if isinstance(x, StructArray):
        names = tuple(x[0]) if x else ()
        return ("struct", _shape(x.dims), names,
                tuple(tuple(from_evans(s.get(n)) for n in names) for s in x))
    if isinstance(x, Cell):
        return ("cell", _shape(x.nd or x.dims),
                tuple(from_evans(e) for e in x))
    if isinstance(x, (bool, int, float, complex, np.number, np.bool_)):
        return _num(np.asarray(x), (1, 1))
    if isinstance(x, np.ndarray) and x.dtype.kind in "biufc":
        return _num(x, x.shape if x.ndim != 1 else (1, x.size))
    if getattr(x, "ml_class", "") == "datetime":    # as the recorder wrote it
        flat = x.a.reshape(-1, order="F").astype("datetime64[ms]")
        text = [str(v).replace("T", " ") for v in flat]
        text = [t if "." in t else t + ".000" for t in text]
        return ("cell", _shape(x.a.shape), tuple(_char([t]) for t in text))
    if type(x).__name__ == "Sparse":
        from evans.console.lib_sparse import dense
        return from_evans(dense(x))
    return ("obj", type(x).__name__)


def same(a, b, rtol: float = RTOL) -> bool:
    """Whether two normal forms agree, numbers to ``rtol``."""
    if a[0] != b[0]:
        # An empty numeric array and an empty char or cell are both "[]".
        return _is_empty(a) and _is_empty(b)
    kind = a[0]
    if kind == "num":
        if a[1] != b[1]:
            return False
        x, y = a[2], b[2]
        return (np.allclose(x.real, y.real, rtol=rtol, atol=ATOL, equal_nan=True)
                and np.allclose(x.imag, y.imag, rtol=rtol, atol=ATOL,
                                equal_nan=True))
    if kind == "char":
        return a[1] == b[1]
    if kind == "cell":
        return (a[1] == b[1] and len(a[2]) == len(b[2])
                and all(same(p, q, rtol) for p, q in zip(a[2], b[2])))
    if kind == "struct":
        if a[1] != b[1] or a[2] != b[2] or len(a[3]) != len(b[3]):
            return False
        return all(same(p, q, rtol) for r, s in zip(a[3], b[3])
                   for p, q in zip(r, s))
    return a == b


def _is_empty(a) -> bool:
    return ((a[0] == "num" and a[2].size == 0) or (a[0] == "char" and not a[1])
            or (a[0] == "cell" and not a[2]))


# ──────────────────────────────────────────────────────────────
#  Replaying a probe
# ──────────────────────────────────────────────────────────────

def _field(r, name):
    v = r[name]
    v = np.asarray(v).reshape(-1)
    if v.size == 0:
        return "" if v.dtype.kind == "U" else None
    return str(v[0]) if v.dtype.kind == "U" else v[0]


def load_reference() -> list[dict]:
    import scipy.io as sio
    ref = sio.loadmat(str(reference_path()))["ref"].reshape(-1)
    probes = []
    for r in ref:
        probes.append({
            "id": int(_field(r, "id")),
            "code": _field(r, "code"),
            "ok": bool(_field(r, "ok")),
            "cls": _field(r, "cls"),
            "sz": [int(n) for n in np.asarray(r["sz"]).reshape(-1)],
            "value": r["value"],
            "err_id": _field(r, "err_id"),
        })
    return probes


def _evans_run(it, code: str) -> str:
    """Run MATLAB in ``it``; the first error, or ``""``."""
    try:
        results = it.run_script(code, "matlab")
    except Exception as exc:                        # noqa: BLE001
        return f"{type(exc).__name__}: {exc}"
    return next((r.error for r in results if r.error), "")


def compare(probe: dict) -> str:
    """Why Evans and MATLAB differ on ``probe``, or ``""`` when they agree."""
    it = Interpreter()
    error = _evans_run(it, probe["code"])
    if not probe["ok"]:
        return "" if error else "MATLAB errors, Evans answers"
    if error:
        return f"MATLAB answers, Evans errors: {error.splitlines()[0]}"
    if "out" not in it.namespace:
        return "Evans did not set out"
    error = _evans_run(it, "c__ = class(out); s__ = size(out);")
    if error:
        return f"class/size of out failed: {error.splitlines()[0]}"
    cls = str(it.namespace["c__"])
    size = [int(n) for n in np.asarray(it.namespace["s__"]).reshape(-1)]
    want_cls, want_size = probe["cls"], probe["sz"]
    if cls != want_cls:
        return f"class {cls}, MATLAB {want_cls}"
    if size != want_size:
        return f"size {size}, MATLAB {want_size}"
    if cls not in _PLAIN:                           # an object: class only
        return ""
    value = it.namespace["out"]
    if cls in _CONVERT:
        error = _evans_run(it, _CONVERT[cls])
        if error:
            return f"converting {cls} failed: {error.splitlines()[0]}"
        value = it.namespace["p__"]
    got = from_evans(value)
    want = from_mat(probe["value"], want_cls)
    if not same(got, want, LOOSE.get(probe["id"], RTOL)):
        return f"value {_short(got)}, MATLAB {_short(want)}"
    return ""


def _short(form) -> str:
    text = repr(form if form[0] != "num" else (form[1], form[2].tolist()))
    return text if len(text) < 160 else text[:157] + "..."


# ──────────────────────────────────────────────────────────────
#  The tests
# ──────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def outcomes(tmp_path_factory):
    """Every probe's difference (``""`` when it agrees), by id."""
    if not reference_path().is_file():
        pytest.skip(f"no MATLAB reference recording at {reference_path()} "
                    "(it is not in git; set EVANS_REFERENCE_MAT)")
    previous = set_figure_sink(recording_sink())
    here = os.getcwd()
    os.chdir(tmp_path_factory.mktemp("reference"))
    try:
        return {p["id"]: compare(p) for p in load_reference()}
    finally:
        os.chdir(here)
        set_figure_sink(previous)


def test_every_probe_matches_matlab(outcomes):
    new = {k: why for k, why in outcomes.items() if why and k not in KNOWN}
    assert not new, "Evans differs from MATLAB R2023a:\n" + "\n".join(
        f"  {k}: {why}" for k, why in sorted(new.items()))


def test_known_differences_still_differ(outcomes):
    fixed = sorted(k for k in KNOWN if not outcomes.get(k))
    assert not fixed, ("These probes now match MATLAB; take them off KNOWN: "
                       f"{fixed}")


def test_known_list_is_well_formed():
    assert all(1 <= k <= 496 and why.strip() for k, why in KNOWN.items())
    assert set(LOOSE) <= set(range(1, 497))
    assert not set(LOOSE) & set(KNOWN)


def test_the_comparison_tells_values_apart():
    """Runs without the recording: the normal forms catch each difference."""
    row = np.array([[1, 2, 3]], dtype=np.uint8)     # saved as uint8
    assert same(from_evans(np.array([[1.0, 2.0, 3.0]])), from_mat(row, "double"))
    assert not same(from_evans(np.array([[1.0], [2.0], [3.0]])),
                    from_mat(row, "double"))
    assert not same(from_evans(np.array([[1.0, 2.0, 3.5]])),
                    from_mat(row, "double"))
    assert same(from_evans(8.0), from_mat(np.array([[8.0011]])), 2e-2)
    assert not same(from_evans(8.0), from_mat(np.array([[8.0011]])))
    assert same(from_evans(np.nan), from_mat(np.array([[np.nan]])))
    assert same(from_evans(CharMatrix(["ab", "cd"])),
                from_mat(np.array(["ab", "cd"])))
    assert not same(from_evans("ab"), from_mat(np.array(["ba"])))
    cell = np.empty((1, 2), dtype=object)
    cell[0, 0], cell[0, 1] = np.array([[1]], dtype=np.uint8), np.array(["x"])
    assert same(from_evans(Cell([1.0, "x"])), from_mat(cell))
    assert not same(from_evans(Cell([1.0, "y"])), from_mat(cell))
    strings = np.empty((1, 1), dtype=object)
    strings[0, 0] = np.array(["x"])
    assert same(from_evans(Str("x")), from_mat(strings))  # string → cellstr
    rec = np.zeros((1, 1), dtype=[("a", object), ("b", object)])
    rec[0, 0] = (np.array([[1]], dtype=np.uint8), np.array(["t"]))
    assert same(from_evans(Struct(a=1.0, b="t")), from_mat(rec))
    assert not same(from_evans(Struct(a=1.0, c="t")), from_mat(rec))
