"""
Functions no other test names, each against an answer that follows from its
definition. Every line is MATLAB code that must come out true.
"""

import pytest

from evans.console.interpreter import Interpreter

SETUP = """
A = [0 1; -2 -3]; B = [0; 1]; C = [1 0]; Q = eye(2); R = 1;
near = @(a, b) all(abs(double(a(:)) - double(b(:))) < 1e-6);
"""

CASES = """
# Riccati equations: the residual is zero and the loop is stable
[X, K, L] = icare(A, B, Q, R); near(A'*X + X*A - X*B*B'*X + Q, zeros(2)) && near(K, B'*X) && all(real(L) < 0)
[X, L, K] = care(A, B, Q); near(A'*X + X*A - X*B*B'*X + Q, zeros(2)) && near(K, B'*X) && all(real(L) < 0)
F = [0.9 0.1; 0 0.8]; [X, K, L] = idare(F, B, Q, R); near(F'*X*F - X - (F'*X*B)/(B'*X*B + 1)*(B'*X*F) + Q, zeros(2)) && all(abs(L) < 1)
F = [0.9 0.1; 0 0.8]; [X, L, K] = dare(F, B, Q, R); near(F'*X*F - X - (F'*X*B)/(B'*X*B + 1)*(B'*X*F) + Q, zeros(2)) && all(abs(L) < 1)
X = sylvester(A, [3 2; 0 5], eye(2)); near(A*X + X*[3 2; 0 5], eye(2))
# systems
abs(hinfnorm(tf(1, [1 0.4 1])) - 1/(0.4*sqrt(1 - 0.04))) < 1e-4
T = [1 1; 0 2]; s2 = ss2ss(ss(A, B, C, 0), T); near(s2.A, T*A/T) && near(s2.B, T*B) && near(s2.C, C/T)
[z, p, k] = tf2zp([2 6], [1 3 2]); near(z, -3) && near(sort(p), [-2; -1]) && near(k, 2)
[n, d] = zp2tf(-3, [-1; -2], 2); near(n, [0 2 6]) && near(d, [1 3 2])
near(db2mag(20), 10) && near(db2mag(-6.0205999132796), 0.5) && near(mag2db(100), 40)
isct(tf(1, [1 1])) && ~isct(tf(1, [1 1], 0.1)) && isdt(tf(1, [1 1], 0.1)) && ~isdt(tf(1, [1 1]))
issiso(tf(1, [1 1])) && ~issiso(ss(A, eye(2), C, [0 0]))
G = tf(1, [1 2]); near(d2c(c2d(G, 0.1, 'tustin'), 'tustin').den{1}, [1 2]) && near(dcgain(d2c(c2d(G, 0.1, 'tustin'), 'tustin')), 0.5)
# stepinfo on 1/(s+1): settled to 5 % after ln(20), to 2 % after ln(50)
near(round(stepinfo(tf(1, [1 1]), 'SettlingTimeThreshold', 0.05).SettlingTime, 2), 3.00) && near(round(stepinfo(tf(1, [1 1])).SettlingTime, 1), 3.9)
# matrices
near(hilb(3), [1 1/2 1/3; 1/2 1/3 1/4; 1/3 1/4 1/5]) && near(invhilb(3)*hilb(3), eye(3))
H = hadamard(8); near(H*H', 8*eye(8)) && all(abs(H(:)) == 1)
near(pascal(4), [1 1 1 1; 1 2 3 4; 1 3 6 10; 1 4 10 20])
near(wilkinson(3), [1 1 0; 1 0 1; 0 1 1])
isequal(blkdiag([1 2], 3), [1 2 0; 0 0 3])
M = [1 2 3; 4 5 6; 7 8 10]; [P, H] = hess(M); near(P*H*P', M) && near(H(3,1), 0) && near(P'*P, eye(3))
M = [1 2 3; 4 5 6; 7 8 10]; [U, T] = schur(M); near(U*T*U', M) && near(T(3,1), 0) && near(U'*U, eye(3))
near(linsolve([2 1; 1 3], [3; 5]), [2 1; 1 3]\\[3; 5])
near(lsqminnorm([1 1], 2), [1; 1])
near(lsqnonneg([1 0; 0 1], [1; -1]), [1; 0])
[G, y] = planerot([3; 4]); near(y, [5; 0]) && near(G*[3; 4], [5; 0])
near(subspace([1; 0], [1; 1]), pi/4)
condest([1 0; 0 100]) == 100
isdiag(eye(3)) && ~isdiag([1 1; 0 1]) && istriu([1 1; 0 1]) && isbanded([1 1; 0 1], 0, 1) && ~isbanded([1 0; 1 1], 0, 1)
issymmetric([1 2; 2 1]) && ~issymmetric([1 2; 3 1]) && ishermitian([1 2i; -2i 1]) && ~issymmetric([1 2i; -2i 1])
isequal(pagetranspose(cat(3, [1 2; 3 4], [5 6; 7 8])), cat(3, [1 3; 2 4], [5 7; 6 8]))
isequal(pagectranspose(1i*ones(2, 1)), -1i*ones(1, 2))
isequal(mat2cell([1 2 3; 4 5 6], [1 1], [2 1]), {[1 2], 3; [4 5], 6})
isequal(bsxfun(@plus, [1; 2], [10 20]), [11 21; 12 22])
# special functions
near(besselj(0, 1), 0.765197686557967) && near(bessely(0, 1), 0.088256964215677)
near(besseli(0, 1), 1.266065877752008) && near(besselk(0, 1), 0.421024438240708) && near(besselh(0, 1), besselj(0, 1) + 1i*bessely(0, 1))
near(airy(0), 0.355028053887817) && near(airy(0, 1), 0.135292416312881)
near(erfcx(1), exp(1)*erfc(1)) && near(cospi([0 0.5 1]), [1 0 -1]) && cospi(0.5) == 0
near(pow2(3), 8) && near(pow2(3, 2), 12) && nextpow2(1000) == 10 && nextpow2(1024) == 10
# text: a format goes to every element, one line for each row of the matrix
isequal(num2str([1 2; 30 4], '%d '), ['1 2 '; '30 4']) && isequal(num2str([1 2; 30 4], '%5d'), [' 1    2'; '30    4'])
isequal(num2str([1 2 3], '%d '), '1 2 3') && isequal(num2str(42.67, '% 10.2f'), '42.67') && isequal(num2str([1; 22], 'x%d'), ['x1 '; 'x22'])
# statistics
near(movvar([1 2 4 8], 3), [0.5 7/3 28/3 8]) && isequal(movmin([3 1 2 5], 3), [1 1 1 2]) && isequal(movsum([1 2 3 4], 3), [3 6 9 7])
isequal(movprod([1 2 3 4], 2), [1 2 6 12])
near(movstd([1 2 4 8], 3), sqrt([0.5 7/3 28/3 8])) && near(movstd([1 2 4 8], 3, 1), sqrt([0.25 14/9 56/9 4]))
near(normalize([1 2 3 4], 'scale'), [1 2 3 4]/std([1 2 3 4])) && near(normalize([1 2 3], 'range'), [0 0.5 1])
nanmean([1 NaN 3]) == 2 && nansum([1 NaN 3]) == 4 && nanmin([4 NaN 3]) == 3 && near(nanstd([1 NaN 3]), sqrt(2))
near(rssq([3 4]), 5) && peak2peak([3 -1 4]) == 5
[lo, hi] = bounds([3 1 2]); lo == 1 && hi == 3
isequal(size(pdist([0 0; 3 4; 6 8])), [1 3]) && near(pdist([0 0; 3 4; 6 8]), [5 10 5]) && near(squareform([5 10 5]), [0 5 10; 5 0 5; 10 5 0])
near(pdist2([0 0], [3 4; 6 8]), [5 10])
near(mvnpdf([0 0]), 1/(2*pi))
[m, s] = normfit([1 2 3 4]); near(m, 2.5) && near(s, std([1 2 3 4]))
[h, p] = ttest2([1 2 3 4], [1 2 3 4]); h == 0 && near(p, 1)
near(gausswin(3), [exp(-3.125); 1; exp(-3.125)])
isequal(histcounts2([0.5 1.5 1.5], [0.5 0.5 1.5], 0:2, 0:2), [1 0; 1 1])
# signals
isequal(rectpuls([-0.6 -0.5 0 0.4 0.5]), [0 1 1 1 0]) && near(tripuls([-0.5 0 0.25]), [0 1 0.5])
near(chirp(0, 1, 1, 5), 1)
h = hilbert(cos(2*pi*(0:7)/8)); near(real(h), cos(2*pi*(0:7)/8)) && near(imag(h), sin(2*pi*(0:7)/8))
near(ifftn(fftn(magic(4))), magic(4)) && near(fftn([1 2; 3 4]), fft2([1 2; 3 4]))
isequal(filter2([1 1], [1 2 3]), [3 5 3])
near(interpft([1 0 -1 0], 8), cos(2*pi*(0:7)/8))
# integrals and pieces
near(quad2d(@(x, y) x.*y, 0, 1, 0, 2), 1) && near(dblquad(@(x, y) x.*y, 0, 1, 0, 2), 1) && near(quadl(@(x) x.^2, 0, 3), 9)
near(triplequad(@(x, y, z) x + y + z, 0, 1, 0, 1, 0, 1), 1.5)
pp = mkpp([0 1 2], [1 0; 2 1]); near(ppval(pp, [0.5 1.5]), [0.5 2])
[b, c, l, k, d] = unmkpp(mkpp([0 1 2], [1 0; 2 1])); isequal(b, [0 1 2]) && l == 2 && k == 2 && d == 1
near(makima(1:4, 2*(1:4), 2.5), 5)
[t, y] = ode23tb(@(t, y) -y, [0 1], 1); abs(y(end) - exp(-1)) < 1e-2
isequal(convhull([0 1 1 0 0.5], [0 0 1 1 0.5]), [1; 2; 3; 4; 1])
# order and membership
issorted([1 2 2 3]) && ~issorted([1 3 2]) && issorted([3 2 1], 'descend')
isbetween(datetime(2026, 1, 2), datetime(2026, 1, 1), datetime(2026, 1, 3))
isequal(ismembertol([1 2], 1 + 1e-13), [true false]) && near(uniquetol([1 1+1e-13 2]), [1 2])
# text
[p, n, e] = fileparts('a/b/c.txt'); strcmp(p, 'a/b') && strcmp(n, 'c') && strcmp(e, '.txt')
isvarname('a1') && ~isvarname('1a') && iskeyword('for') && ~iskeyword('fort')
strcmp(strjust(['a  '; 'bb '], 'right'), ['  a'; ' bb'])
strcmp(insertBefore('abc', 'c', 'X'), 'abXc') && strcmp(eraseBetween('a(b)c', '(', ')'), 'a()c')
isstring(convertCharsToStrings('a')) && ischar(convertStringsToChars("a")) && isStringScalar("a") && ~isStringScalar('a')
islogical(true) && ~islogical(1)
isequal(namedargs2cell(struct('a', 1, 'b', 2)), {'a', 1, 'b', 2})
# colours
near(hsv2rgb([0 1 1]), [1 0 0]) && near(hsv2rgb([1/3 1 1]), [0 1 0])
# times
isequal(milliseconds(seconds(2)), 2000) && isduration(hours(1)) && iscalendarduration(caldays(1))
isequal(datetime(2026, 1, 1) + calweeks(1), datetime(2026, 1, 8)) && isequal(datetime(2026, 1, 1) + calquarters(1), datetime(2026, 4, 1))
near(posixtime(datetime(1970, 1, 2)), 86400) && isweekend(datetime(2026, 12, 27)) && ~isweekend(datetime(2026, 12, 28))
[y, m, d] = ymd(datetime(2026, 12, 27)); y == 2026 && m == 12 && d == 27
isequal(timeofday(datetime(2026, 1, 1, 6, 0, 0)), hours(6))
# categories
c = categorical({'a', 'b', 'a'}); isequal(categories(addcats(c, 'z')), {'a'; 'b'; 'z'}) && isequal(categories(removecats(c, 'b')), {'a'})
c = categorical({'a', 'b', 'a'}); isequal(categories(renamecats(c, 'a', 'q')), {'q'; 'b'}) && isequal(categories(reordercats(c, {'b', 'a'})), {'b'; 'a'})
c = categorical({'a', 'b', 'a'}); isequal(categories(mergecats(c, {'a', 'b'}, 'ab')), {'ab'}) && isequal(cellstr(setcats(c, {'a', 'b', 'c'})), cellstr(c))
isequal(size(cellstr(categorical({'a', 'b', 'a'}))), [1 3]) && isequal(size(cellstr(['ab'; 'cd'])), [2 1])
c = categorical({'lo', 'hi'}, {'lo', 'hi'}, 'Ordinal', true); isordinal(c) && iscategorical(c) && iscategory(c, 'lo') && ~iscategory(c, 'mid')
# tables
T = cell2table({1, 'x'; 2, 'y'}, 'VariableNames', {'n', 's'}); isequal(T.n, [1; 2]) && isequal(movevars(T, 's', 'Before', 'n').Properties.VariableNames, {'s', 'n'})
# files
isfolder(tempdir) && ~isfile(tempdir) && ~isfolder('no/such/place')
f = [tempname '.txt']; writelines(["one"; "two"], f); r = readlines(f); ok = r(1) == "one" && r(2) == "two" && isfile(f); delete(f); ok
"""

LINES = [line for line in CASES.strip().splitlines()
         if not line.startswith("#")]


def last_statement(line: str) -> tuple[str, str]:
    """``line`` split at its last ``; `` outside brackets."""
    depth, cut = 0, 0
    for i, c in enumerate(line):
        depth += (c in "([{") - (c in ")]}")
        if c == ";" and depth == 0:
            cut = i + 1
    return line[:cut], line[cut:].strip()


def run(code: str):
    """The last statement that ran: the first that failed, if one did."""
    return Interpreter().run_script(code, "matlab")[-1]


@pytest.mark.parametrize("line", LINES, ids=lambda s: s[:60])
def test_the_answer_is_the_one_the_definition_gives(line):
    first, claim = last_statement(line)
    result = run(f"{SETUP}\n{first}\nassert({claim})")
    assert result.ok, f"{result.output}{result.error}"


@pytest.mark.parametrize("call, wanted", [
    ("mustBeNumeric('a')", "numeric"), ("mustBeA(1, 'char')", "char"),
    ("mustBeFile('no/such.txt')", "file"), ("mustBeVector(ones(2))", "vector"),
    ("mustBeFolder('no/such')", "folder"), ("mustBeText(1)", "character"),
    ("mustBeInRange(5, 1, 3)", ""), ("mustBeMember(5, [1 2])", "member"),
    ("mustBeNonempty([])", "empty"), ("mustBeNonzeroLengthText('')", "text"),
    ("mustBeNumericOrLogical('a')", "numeric"), ("mustBeFloat(int8(1))", ""),
    ("mustBeScalarOrEmpty([1 2])", "scalar"), ("mustBeTextScalar({'a'})", "character"),
])
def test_a_validator_refuses_what_it_should(call, wanted):
    result = run(call)
    assert not result.ok and wanted in result.error
