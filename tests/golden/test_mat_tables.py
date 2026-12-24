"""
Tables, timetables, strings, dates and maps read from ``.mat`` files written by
MATLAB, version 5 and 7.3. The files are built here byte by byte, since Evans
cannot write such objects.
"""

import itertools
import struct

import numpy as np
import pytest

from evans.console.interpreter import Interpreter

INT8, UINT8, INT32, UINT32 = 1, 2, 5, 6
KINDS = {"f8": (6, 9), "u1": (9, UINT8), "i1": (8, INT8), "i4": (12, INT32),
         "u4": (13, UINT32), "u8": (15, 13)}
MAGIC = 0xDD000000


class Obj:
    """An object to store: its class and its properties."""

    def __init__(self, cls, **props):
        self.cls, self.props = cls, props


class Index:
    """The hidden part's index and its property values."""

    def __init__(self):
        self.names, self.classes, self.objects = [], [], []
        self.heap = []

    def name(self, text):
        if text not in self.names:
            self.names.append(text)
        return self.names.index(text) + 1

    def add(self, obj):
        if obj.cls not in self.classes:
            self.classes.append(obj.cls)
        cls = self.classes.index(obj.cls) + 1
        self.objects.append(None)
        me = len(self.objects)
        fields = []
        for k, v in obj.props.items():
            self.heap.append(None)
            at = len(self.heap) - 1
            self.heap[at] = self.swap(v)
            fields.append((self.name(k), 1, at))
        self.objects[me - 1] = (cls, fields)
        return np.array([[MAGIC, 2, 1, 1, me, cls]], "u4").T

    def swap(self, v):
        """``v`` with its objects as references."""
        if isinstance(v, Obj):
            return self.add(v)
        if isinstance(v, list):
            return [self.swap(x) for x in v]
        if isinstance(v, dict):
            return {k: self.swap(x) for k, x in v.items()}
        return v

    def bytes(self):
        classes = [0, 0, 0, 0]
        for c in self.classes:
            space, _, text = c.rpartition(".")
            classes += [self.name(space) if space else 0, self.name(text), 0, 0]
        objects, blocks = [0] * 6, [0, 0]
        for k, (cls, fields) in enumerate(self.objects, 1):
            objects += [cls, 0, 0, 0, k, 0]
            blocks += [len(fields), *(n for f in fields for n in f)]
            blocks += [0] * (len(blocks) % 2)
        text = b"".join(n.encode() + b"\0" for n in self.names)
        text += b"\0" * (-len(text) % 8)
        at = 40 + len(text)
        starts = [at]
        for part in (classes, [], objects, blocks, []):
            starts.append(starts[-1] + 4 * len(part))
        body = np.array(classes + objects + blocks, "<u4").tobytes()
        head = struct.pack("<10I", 4, len(self.names), *starts, 0, 0)
        return head + text + body


# ── version 5 ─────────────────────────────────────────────────────

def element(kind, data):
    return struct.pack("<II", kind, len(data)) + data + b"\0" * (-len(data) % 8)


def matrix(cls, dims, name, *parts):
    return element(14, element(UINT32, struct.pack("<II", cls, 0))
                   + element(INT32, struct.pack("<ii", *dims))
                   + element(INT8, name.encode()) + b"".join(parts))


def opaque(name, cls, inner):
    return element(14, element(UINT32, struct.pack("<II", 17, 0))
                   + element(INT8, name.encode()) + element(INT8, b"MCOS")
                   + element(INT8, cls.encode()) + inner)


def pack(name, v):
    if isinstance(v, str):
        return matrix(4, (1, len(v)), name,
                      element(4, v.encode("utf-16-le")))
    if isinstance(v, list):
        return matrix(1, (1, len(v)), name, *(pack("", x) for x in v))
    if isinstance(v, dict):
        keys = b"".join(k.encode().ljust(32, b"\0") for k in v)
        return matrix(2, (1, 1), name, element(INT32, struct.pack("<i", 32)),
                      element(INT8, keys), *(pack("", x) for x in v.values()))
    v = np.atleast_2d(v)
    cls, kind = KINDS[v.dtype.str[1:]]
    return matrix(cls, v.shape, name, element(kind, v.tobytes("F")))


def write5(path, variables):
    index, body = Index(), b""
    for name, v in variables.items():
        swapped = index.swap(v)
        body += (opaque(name, v.cls, pack("", swapped)) if isinstance(v, Obj)
                 else pack(name, swapped))
    cells = [np.frombuffer(index.bytes(), "u1").reshape(-1, 1),
             np.zeros((0, 0)), *index.heap]
    keys = b"MCOS".ljust(32, b"\0")
    inner = matrix(2, (1, 1), "", element(INT32, struct.pack("<i", 32)),
                   element(INT8, keys), opaque("", "FileWrapper__",
                                               pack("", cells)))
    hidden = np.frombuffer(b"\x00\x01IM\0\0\0\0" + inner, "u1")
    header = (b"MATLAB 5.0 MAT-file".ljust(116)
              + struct.pack("<Q", 128 + len(body)) + b"\x00\x01IM")
    path.write_bytes(header + body + pack("", hidden.reshape(1, -1)))


# ── version 7.3 ───────────────────────────────────────────────────

def write73(path, variables):
    h5py = pytest.importorskip("h5py")
    index = Index()
    swapped = {k: index.swap(v) for k, v in variables.items()}
    with h5py.File(path, "w", userblock_size=512) as f:
        refs, count = f.create_group("#refs#"), itertools.count()

        def tag(d, cls):
            d.attrs["MATLAB_class"] = np.bytes_(cls)
            return d

        def put(group, name, v):
            if isinstance(v, str):
                return tag(group.create_dataset(name, data=np.array(
                    [[ord(c)] for c in v], "u2")), "char")
            if isinstance(v, dict):
                g = tag(group.create_group(name), "struct")
                for k, x in v.items():
                    put(g, k, x)
                return g
            if isinstance(v, list):
                items = [put(refs, f"r{next(count)}", x).ref for x in v]
                d = group.create_dataset(name, (len(v), 1),
                                         dtype=h5py.ref_dtype)
                d[:, 0] = items
                return tag(d, "cell")
            v = np.atleast_2d(v)
            d = group.create_dataset(name, data=v.T)
            if v.dtype == np.uint32 and v.flat[0] == MAGIC:
                d.attrs["MATLAB_object_decode"] = np.int32(3)
                return tag(d, index.classes[int(v.flat[-1]) - 1])
            return tag(d, {"f8": "double", "u1": "uint8", "u8": "uint64",
                           "i1": "int8", "i4": "int32"}[v.dtype.str[1:]])

        for name, v in swapped.items():
            put(f, name, v)
        cells = [np.frombuffer(index.bytes(), "u1").reshape(-1, 1),
                 np.zeros((1, 1)), *index.heap]
        put(f.create_group("#subsystem#"), "MCOS", cells)
    with open(path, "r+b") as out:
        out.write(b"MATLAB 7.3 MAT-file".ljust(116) + b"\0" * 8 + b"\x00\x02IM")


@pytest.fixture(params=[write5, write73], ids=["v5", "v7.3"])
def write(request, tmp_path):
    def make(**variables):
        path = tmp_path / "data.mat"
        request.param(path, variables)
        return path.as_posix()
    return make


def run(code):
    r = Interpreter().run_script(code, "matlab")[-1]
    assert not r.error, r.error
    return r.output


# ── what MATLAB stores for each class ─────────────────────────────

def string(*texts):
    """A row of strings; None is <missing>."""
    text = "".join(t or "" for t in texts).encode("utf-16-le")
    text += b"\0" * (-len(text) % 8)
    sizes = [2**64 - 1 if t is None else len(t) for t in texts]
    return Obj("string", any=np.concatenate(
        [np.array([1, 2, 1, len(texts), *sizes], "u8"),
         np.frombuffer(text, "u8")]).reshape(1, -1))


def dates(*ms, fmt="", tz=""):
    return Obj("datetime", data=np.array([ms], float).T, fmt=fmt, tz=tz)


def table(**columns):
    n = float(len(columns["v"]))
    return Obj("table", data=list(columns.values()), ndims=2.0, nrows=n,
               nvars=float(len(columns)), varnames=list(columns),
               props={"Description": "from MATLAB"})


def column(*v):
    return np.array([v], float).T


JUNE = 1718445600000.0                            # 2024-06-15 10:00 UTC


def test_a_table(write):
    path = write(T=table(SoC=column(0, 0.5, 1), v=column(3, 3.6, 4.2)),
                 x=np.array([[5.0]]))
    out = run(f'load("{path}"); disp(class(T)), disp(T.v(2)), '
              f'disp(T.Properties.VariableNames), disp(height(T)), disp(x)')
    assert "Warning" not in out
    assert out.split()[:2] == ["table", "3.6000"]
    assert "SoC" in out and out.split()[-2:] == ["3", "5"]


def test_strings_and_missing(write):
    path = write(s=string("Zażółć"), a=string("one", None, "three"))
    assert run(f'load("{path}"); disp(class(s)), disp(s + "!"), '
               f'disp(size(a)), disp(ismissing(a)), disp(a(3))').split() == [
        "string", "Zażółć!", "1", "3", "0", "1", "0", "three"]


def test_datetime_and_its_time_zone(write):
    path = write(t=dates(JUNE + 0.5, float("nan")),
                 w=dates(JUNE, tz="Europe/Warsaw", fmt="yyyy-MM-dd HH:mm"))
    out = run(f'load("{path}"); disp(t(1)), disp(isnat(t)), disp(w)')
    assert "15-Jun-2024 10:00:00" in out
    assert "2024-06-15 12:00" in out              # the clock in Warsaw


def test_duration_and_categorical(write):
    path = write(d=Obj("duration", millis=column(1500, 60000), fmt="s"),
                 c=Obj("categorical", categoryNames=["low", "high"],
                       codes=np.array([[2, 1, 0]], "u1").T,
                       isOrdinal=np.array([[0]], "u1")))
    out = run(f'load("{path}"); disp(seconds(d)), disp(string(c(1))), '
              f'disp(isundefined(c(3))), disp(categories(c))')
    assert out.split()[:4] == ["1.5000", "60.0000", "high", "1"]


def test_timetable_with_listed_and_even_times(write):
    def tt(times):
        return Obj("timetable", any={
            "data": [column(1, 2, 3)], "dimNames": ["When", "Variables"],
            "varNames": ["X"], "numRows": 3.0, "rowTimes": times})
    path = write(A=tt(dates(JUNE, JUNE + 1000, JUNE + 2000)), B=tt(
        {"origin": Obj("duration", millis=column(0), fmt="s"),
         "specifiedAsRate": np.array([[1]], "u1"),
         "sampleRate": 100.0}))
    out = run(f'load("{path}"); disp(A.When(3)), disp(A.X(2)), '
              f'disp(seconds(B.When(3)))')
    assert out.split() == ["15-Jun-2024", "10:00:02", "2", "0.0200"]


def test_a_map(write):
    path = write(m=Obj("containers.Map", serialization={
        "keys": ["a", "b"], "values": [1.0, "two"], "keyType": "char",
        "valueType": "any"}))
    assert run(f'load("{path}"); disp(m("b")), disp(m.Count)').split() == [
        "two", "2"]


def test_objects_inside_structs_and_tables(write):
    path = write(S={"cell1": table(when=dates(JUNE, JUNE), v=column(1, 2)),
                    "note": string("hi")})
    out = run(f'load("{path}"); disp(year(S.cell1.when(1))), '
              f'disp(S.cell1.v(2)), disp(S.note)')
    assert out.split() == ["2024", "2", "hi"]


def test_an_unknown_class_is_still_named(write):
    path = write(f=Obj("cfit", a=1.0), s=string("ok"))
    out = run(f'load("{path}"); disp(s)')
    assert "'f' of class 'cfit' cannot be loaded" in out and "ok" in out


def test_append_still_refuses_to_lose_a_table(write):
    path = write(T=table(v=column(1, 2)))
    before = open(path, "rb").read()
    r = Interpreter().run_script(f'y = 1; save("{path}", "y", "-append")',
                                 "matlab")[-1]
    assert "T" in (r.error or "")
    assert open(path, "rb").read() == before
