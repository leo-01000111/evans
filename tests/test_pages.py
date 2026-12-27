"""Arrays with three dimensions: a function that works down columns does so on
every page. They read the pages side by side, as one wide matrix."""

import numpy as np
import pytest

from evans.console.interpreter import Interpreter

DATA = "rng(1); a = rand(4, 3, 2); r = round(3*a); "
EACH = """mode(%s) var(%s) iqr(%s) skewness(%s) kurtosis(%s) mad(%s) prctile(%s,30)
quantile(%s,0.3) geomean(%s) harmmean(%s) peak2peak(%s) rssq(%s) zscore(%s) normalize(%s)
normalize(%s,'range') movmean(%s,2) movsum(%s,2) movmedian(%s,2) movmax(%s,2) movstd(%s,2)
smoothdata(%s,'movmean',2) isoutlier(%s) detrend(%s) detrend(%s,0) filter(1,[1,0.5],%s)
medfilt1(%s,3) unwrap(%s) hilbert(%s) dct(%s) fft(%s) ifft(%s) fft(%s,8) fft(%s,[],2)
histc(%s,0:3) downsample(%s,2) upsample(%s,2) trapz(%s) cumtrapz(%s) trapz([1,2,4,5],%s)
trapz(%s,2) cumtrapz(%s,2) mode(%s,2) var(%s,0,2) var(%s,1) prctile(%s,30,2)
sum(%s) std(%s) median(%s) sort(%s) cumsum(%s) diff(%s) max(%s) mean(%s)""".split()


@pytest.mark.parametrize("call", EACH)
def test_each_page_has_the_answer_of_its_matrix(call):
    it = Interpreter()
    for v in "ar":
        results = it.run_matlab(
            f"{DATA} o = {call % v}; p = {call % (v + '(:,:,1)')}; "
            f"q = {call % (v + '(:,:,2)')}; same = size(o, 3) == 2;")
        assert all(x.ok for x in results), [x.error for x in results if not x.ok]
        got = it.variables()
        assert got["same"]
        o = np.asarray(got["o"])
        for k, page in enumerate("pq"):
            assert np.allclose(o[:, :, k], np.atleast_2d(got[page]), equal_nan=True)


@pytest.mark.parametrize("call", """mode(%s,3) var(%s,0,3) trapz(%s,3) cumtrapz(%s,3)
fft(%s,[],3) prctile(%s,30,3) movmean(%s,2,3) filter(1,[1,0.5],%s,[],3)""".split())
def test_the_third_dimension(call):
    """The same as the columns of the array turned so that they are the depth."""
    it = Interpreter()
    column = call.replace(",3)", ",1)")
    results = it.run_matlab(f"{DATA} b = permute(r, [3 1 2]); o = {call % 'r'}; "
                            f"p = ipermute({column % 'b'}, [3 1 2]); "
                            f"same = isequal(size(o), size(p)) && norm(o(:)-p(:)) < 1e-12;")
    assert all(x.ok for x in results), [x.error for x in results if not x.ok]
    assert it.variables()["same"]


@pytest.mark.parametrize("claim", [
    "var(reshape([1 2 4], 1, 1, 3)) == var([1 2 4])",
    "trapz(reshape([1 2 4], 1, 1, 3)) == 4.5",
    "isequal(mode(r, 'all'), mode(r(:)))", "abs(var(a, 0, 'all') - var(a(:))) < 1e-12",
    "strcmp(class(mode(int8(r))), 'int8')",
    # Empty ones keep their other sizes too.
    "isequal(size(sum(zeros(0, 3, 2))), [1 3 2])", "isequal(size(max(zeros(2, 0, 3))), [1 0 3])",
    "isequal(size(mean(zeros(2, 0, 3), 3)), [2 0])", "~any(any(prod(zeros(0, 3, 2)) - 1))",
    "isequal(size(any(zeros(0, 3, 2))), [1 3 2])", "isequal(size(sum(zeros(2, 0, 3))), [1 0 3])",
    "isequal(size(zeros(0, 1)'), [1 0])", "isequal(size(linspace(0, 1, 0)), [1 0])"])
def test_one_answer(claim):
    it = Interpreter()
    results = it.run_matlab(f"{DATA} q = {claim};")
    assert all(x.ok for x in results), [x.error for x in results if not x.ok]
    assert it.variables()["q"]


@pytest.mark.parametrize("source", ["cov(a)", "corrcoef(a)", "triu(a)", "kron(a, 2)"])
def test_a_matrix_function_says_so(source):
    error = list(Interpreter().run_matlab(DATA + source))[-1].error
    assert "must be a matrix" in error


def test_the_number_of_arguments_is_still_checked():
    for source, words in (("fft()", "Not enough"), ("filter(1, 2)", "Not enough"),
                          ("fft(1, 2, 1, 4)", "Too many")):
        assert words in list(Interpreter().run_matlab(source))[-1].error


def test_series_and_parallel_do_not_read_indices_as_gains():
    G = "G = tf(1, [1 1]); "
    for call in ("series(G, G, 1, 2)", "parallel(G, G, 1, 1, 1, 1)"):
        assert "index vectors" in list(Interpreter().run_matlab(G + call))[-1].error
    it = Interpreter()
    it.run_matlab(G + "q = dcgain(series(G, G, 1, 1)) + dcgain(series(G, G, 3));")
    assert it.variables()["q"] == pytest.approx(4)


def test_validateattributes_knows_the_integer_classes():
    it = Interpreter()
    assert not any(r.error for r in it.run_matlab(
        "validateattributes(int8(1), {'int8'}, {'positive'}); "
        "validateattributes(single(1), {'single'}, {});"))
