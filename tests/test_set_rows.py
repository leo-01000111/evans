"""The set functions on whole rows, and text tables that keep their width."""

import numpy as np
import pytest

from evans.console import Interpreter


def run(source):
    it = Interpreter()
    results = list(it.run_matlab(source))
    assert all(r.ok for r in results), results[-1].error
    return it.variables()


@pytest.mark.parametrize("name, both", [
    ("union", lambda a, b: a | b), ("intersect", lambda a, b: a & b),
    ("setdiff", lambda a, b: a - b), ("setxor", lambda a, b: a ^ b)])
def test_rows_are_the_members(name, both):
    rng = np.random.default_rng(3)
    for _ in range(20):
        A, B = rng.integers(0, 3, (6, 2)), rng.integers(0, 3, (5, 2))
        want = sorted(both(set(map(tuple, A.tolist())), set(map(tuple, B.tolist()))))
        text = [str(M.tolist()).replace("], [", ";").strip("[]") for M in (A, B)]
        found = run(f"A=[{text[0]}]; B=[{text[1]}]; [q,ia]={name}(A,B,'rows');"
                    f"p=[A(ia,:)];")
        got = np.asarray(found["q"]).reshape(-1, 2)
        assert [tuple(r) for r in got.tolist()] == want
        assert {tuple(r) for r in np.reshape(found["p"], (-1, 2)).tolist()} <= set(want)


def test_rows_with_nan_text_and_the_wrong_width():
    assert np.shape(run("q = union([1 2;NaN 1],[NaN 1],'rows');")["q"]) == (3, 2)
    assert run("q = isequal(union(['ab';'cd'],['cd';'aa'],'rows'),"
               "['aa';'ab';'cd']);")["q"]
    bad = list(Interpreter().run_matlab("union([1 2],[1 2 3],'rows')"))
    assert "same number of columns" in str(bad[-1].error)


def test_setxor_shape_and_order():
    found = run("a = setxor([1 2;3 4],[1 9]); b = setxor([5 1 3],[4 3],'stable');"
                "[c,ia,ib] = setxor([5 1 3],[3 4]);")
    assert np.shape(found["a"]) == (4, 1)
    assert np.ravel(found["b"]).tolist() == [5, 1, 4]
    assert np.ravel(found["ia"]).tolist() == [2, 1]
    assert float(np.ravel(found["ib"])[0]) == 2


def test_a_text_table_keeps_its_rows_equal():
    found = run("a = size(deblank(['a  ';'bb '])); b = string(['ab ';'cde']);"
                "c = size(b);")
    assert np.ravel(found["a"]).tolist() == [2, 2]
    assert np.ravel(found["c"]).tolist() == [2, 1]


def test_structfun_prints_and_keeps_the_fields():
    it = Interpreter()
    out = "".join(r.output for r in it.run_matlab("s.a=[1 2]; s.b=3; structfun(@sum,s)"))
    assert "ans" in out
    found = run("s.a='x'; s.b='y'; q=structfun(@(v)[v '1'],s,'UniformOutput',false);"
                "[m,k]=structfun(@max,struct('a',[1 5]));")
    assert dict(found["q"]) == {"a": "x1", "b": "y1"}
    assert (float(found["m"]), float(found["k"])) == (5, 2)


def test_rgb2gray_of_a_colour_map():
    assert np.allclose(run("q = rgb2gray([1 0 0; 0 1 0]);")["q"],
                       [[0.2989] * 3, [0.5870] * 3], atol=1e-4)
