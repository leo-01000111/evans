# union

The values in either of two sets.

## Syntax

    C = union(A, B)
    C = union(A, B, 'stable')
    [C, ia, ib] = union(...)

## Description

`union(A, B)` is every value of `A` and `B` once, sorted. `A` and `B` may be numeric, logical or char arrays, or cell arrays of character vectors. The result is a row when both inputs are rows, otherwise a column. With `'stable'` the values keep the order they first appear in, `A` before `B`. `ia` and `ib` are column vectors of indices such that `C` holds `A(ia)` and `B(ib)`; a value in both comes from `A`. The `'rows'` option is not in Evans.

## Example

```matlab
union([3 1], [2 1])
[C, ia, ib] = union([5 7 1], [3 1 1])
union({'b', 'a'}, {'c', 'a'})
```

## See also

[intersect](intersect) · [setdiff](setdiff) · [ismember](ismember)
