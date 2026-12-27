"""Char arrays of more than one row: ``a = ['abc'; 'def']``."""

import pytest

from evans.console import Interpreter


@pytest.mark.parametrize("claim", [
    # Assigning
    "a = ['abc'; 'def']; a(1, 2) = 'X'; q = isequal(a, ['aXc'; 'def']);",
    "a = ['abc'; 'def']; a(3, :) = 'ghi'; q = isequal(a, ['abc'; 'def'; 'ghi']);",
    "a = ['abc'; 'def']; a(1, :) = []; q = isequal(a, 'def');",
    "a = 'abc'; a(2, :) = 'def'; q = isequal(a, ['abc'; 'def']);",
    "a = 'abc'; a(2, 5) = 'x'; q = isequal(double(a), [97 98 99 0 0; 0 0 0 0 120]);",
    "a = ['ab'; 'cd']; a(:) = 'q'; q = isequal(a, ['qq'; 'qq']);",
    "s.a = ['ab'; 'cd']; s.a(2, 1) = 'Z'; q = isequal(s.a, ['ab'; 'Zd']);",
    "c = {['ab'; 'cd']}; c{1}(1, 1) = 'Q'; q = isequal(c{1}, ['Qb'; 'cd']);",
    "y = zeros(2); y(:, :) = ['ab'; 'cd']; q = isequal(y, [97 98; 99 100]);",
    # Picking and turning
    "z = 'abc'; q = isequal(size(z'), [3 1]) && isequal(z'', 'abc');",
    "z = 'abc'; q = isequal(z(:), z') && isequal(z(:)', z);",
    "a = ['ab'; 'cd']; q = isequal(a', ['ac'; 'bd']) && isequal(a(:)', 'acbd');",
    "a = ['ab'; 'cd']; q = isequal(a([1 2; 3 4]), ['ac'; 'bd']);",
    "z = 'abcd'; q = isequal(z([1 2; 3 4]), ['ab'; 'cd']);",
    "a = ['ab'; 'cd']; q = isequal(a(a > 'b')', 'cd');",
    "q = ''; for k = ['ab'; 'cd'], q = [q k']; end, q = isequal(q, 'acbd');",
    # Library functions
    "q = isequal(reshape('abcdef', 2, 3), ['ace'; 'bdf']);",
    "q = isequal(reshape('abcdef', [], 1)', 'abcdef');",
    "q = isequal(circshift('abc', 1), 'cab') && isequal(rot90(['ab'; 'cd']), ['bd'; 'ac']);",
    "q = isequal(sortrows(['cba'; 'abc']), ['abc'; 'cba']);",
    "[u, i] = unique(['ab'; 'ab'; 'cd'], 'rows'); q = isequal(u, ['ab'; 'cd']) && i(2) == 3;",
    "q = ismember('cd', ['ab'; 'cd'], 'rows') && ~ismember('ce', ['ab'; 'cd'], 'rows');",
    "q = isequal(num2cell(['ab'; 'cd']), {'a' 'b'; 'c' 'd'});",
    "q = isequal(isspace(['a b'; 'cd ']), logical([0 1 0; 0 0 1]));",
    "q = all(all(isletter(['ab'; 'cd']))) && all(all(isstrprop(['ab'; 'cd'], 'alpha')));",
    "q = isequal(strcat('a', ['b'; 'c'], 'd '), ['abd'; 'acd']);",
    "q = strcmp(mat2str(['ab'; 'cd']), '[''ab'';''cd'']') && strcmp(mat2str(zeros(2, 0)), 'zeros(2,0)');",
])
def test_a_table_of_text(claim):
    it = Interpreter()
    results = list(it.run_matlab(claim))
    assert all(r.ok for r in results), [r.error for r in results]
    assert it.variables()["q"] in (True, 1)


def test_a_third_dimension_is_refused():
    out = list(Interpreter().run_matlab("reshape('abcdefgh', 2, 2, 2)"))
    assert "two dimensions" in out[-1].error
    out = list(Interpreter().run_matlab("a = ['ab'; 'cd']; a(1, :) = {1};"))
    assert "cell" in out[-1].error
