"""
Tables, strings and other objects in a version 5 ``.mat`` file written by
MATLAB. Evans cannot read them, so ``load`` has to say which ones are missing.
The files are built here byte by byte, since Evans cannot write such objects.
"""

import struct

import pytest

from evans.console.interpreter import Interpreter

INT8, INT32, UINT32, DOUBLE, MATRIX = 1, 5, 6, 9, 14


def _element(kind: int, data: bytes) -> bytes:
    return struct.pack("<II", kind, len(data)) + data + b"\0" * (-len(data) % 8)


def _matrix(cls: int, *parts: bytes) -> bytes:
    return _element(MATRIX, _element(UINT32, struct.pack("<II", cls, 0))
                    + b"".join(parts))


def _dims() -> bytes:
    return _element(INT32, struct.pack("<ii", 1, 1))


def _number(name: str, value: float) -> bytes:
    return _matrix(6, _dims(), _element(INT8, name.encode()),
                   _element(DOUBLE, struct.pack("<d", value)))


def _object(name: str, cls: str) -> bytes:
    """A variable of a MATLAB class, as MATLAB stores one."""
    return _matrix(17, _element(INT8, name.encode()), _element(INT8, b"MCOS"),
                   _element(INT8, cls.encode()), _number("", 1.0))


def _struct(name: str, **fields: bytes) -> bytes:
    names = b"".join(f.encode().ljust(32, b"\0") for f in fields)
    return _matrix(2, _dims(), _element(INT8, name.encode()),
                   _element(INT32, struct.pack("<i", 32)),
                   _element(INT8, names), *fields.values())


@pytest.fixture
def write(tmp_path):
    def make(*variables: bytes) -> str:
        path = tmp_path / "data.mat"
        path.write_bytes(b"MATLAB 5.0 MAT-file".ljust(124) + b"\x00\x01IM"
                         + b"".join(variables))
        return path.as_posix()
    return make


def run(code: str):
    return Interpreter().run_script(code, "matlab")[-1]


def test_every_table_is_named_and_the_rest_is_loaded(write):
    path = write(_object("T", "table"), _number("x", 5.0),
                 _object("when", "datetime"))
    r = run(f'S = load("{path}"); disp(fieldnames(S)), disp(S.x)')
    assert not r.error
    assert "Warning: Variable 'T' of class 'table' cannot be loaded" in r.output
    assert "Warning: Variable 'when' of class 'datetime'" in r.output
    assert "None" not in r.output and "5" in r.output


def test_a_table_inside_a_struct_is_named_and_left_empty(write):
    path = write(_struct("cell1", curve=_object("", "table"),
                         capacity=_number("", 2.8)))
    r = run(f'load("{path}"); disp(isempty(cell1.curve)), disp(cell1.capacity)')
    assert not r.error
    assert "'cell1.curve' of class 'table' cannot be loaded" in r.output
    assert "2.8" in r.output


def test_only_the_variables_asked_for_are_warned_about(write):
    path = write(_object("T", "table"), _number("x", 5.0))
    assert "Warning" not in run(f'load("{path}", "x"); disp(x)').output
    assert "Warning" in run(f'load("{path}", "T")').output


def test_append_does_not_destroy_a_table(write):
    path = write(_object("T", "table"), _number("x", 5.0))
    before = open(path, "rb").read()
    r = run(f'y = 1; save("{path}", "y", "-append")')
    assert "cannot read 'T'" in r.error
    assert open(path, "rb").read() == before
    # Replacing the table is what was asked for, so nothing is lost.
    assert not run(f'T = 1; save("{path}", "T", "-append")').error
    assert "Warning" not in run(f'load("{path}")').output
