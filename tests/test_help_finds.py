"""Found while writing help pages: each page's examples were run and read."""

from __future__ import annotations

import numpy as np

from evans import help as pages
from evans.console import Interpreter


def run(code):
    it = Interpreter()
    results = list(it.run_matlab(code))
    assert all(r.ok for r in results), results[-1].error
    return it.variables()


def test_log2_splits_a_number_into_fraction_and_exponent():
    v = run("[f, e] = log2([10 0 -8 Inf NaN 0.3]); [g, h] = log2(1024);"
            "c = class(log2(single(100)));")
    np.testing.assert_array_equal(np.ravel(v["f"]), [0.625, 0, -0.5, np.inf, np.nan, 0.6])
    np.testing.assert_array_equal(np.ravel(v["e"]), [4, 0, 4, 0, 0, -1])
    assert (v["g"], v["h"], v["c"]) == (0.5, 11, "single")


def test_rat_gives_a_row_of_text_for_each_number():
    v = run("a = rat([0.5 pi; 1e-3 2]); h = rat(0.5);"
            "[n, d] = rat([Inf NaN 0 -0.5 0.1]);")
    assert [r.rstrip() for r in v["a"].rows] == [
        "1 + 1/(-2)", "0 + 1/(1000)", "3 + 1/(7 + 1/(16))", "2"]
    assert v["h"] == "1 + 1/(-2)"
    np.testing.assert_array_equal(np.ravel(v["n"]), [1, 0, 0, -1, 1])
    np.testing.assert_array_equal(np.ravel(v["d"]), [0, 0, 1, 2, 10])


def test_a_family_shares_one_page():
    """``help tinv`` opens the page on distributions, and that page exists,
    names the function, and the function exists."""
    it = Interpreter()
    for name, topic in pages.SHARED.items():
        if pages.path(name).exists():           # its own page comes first
            assert pages.load(name).topic == name
            continue
        assert pages.path(topic).exists(), topic
        assert pages.load(name).topic == topic
        (r,) = it.run_matlab(f"known = exist('{name}');")
        assert r.ok and it.variables()["known"], name
