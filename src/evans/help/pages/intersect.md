# intersect

The values two sets have in common.

## Syntax

    C = intersect(A, B)
    C = intersect(A, B, 'stable')
    C = intersect(A, B, 'rows')
    [C, ia, ib] = intersect(...)

## Description

`intersect(A, B)` is every value that is in both `A` and `B`, once, sorted. `A` and `B` may be numeric, logical or char arrays, or cell arrays of character vectors. The result is a row when both inputs are rows, otherwise a column. With `'stable'` the values keep their order in `A`. `ia` and `ib` are column vectors of indices with `C = A(ia)` and `C = B(ib)`. With `'rows'` the members of the sets are whole rows of two matrices with as many columns, and `C = A(ia,:)` gives them back.

## Example

```matlab
intersect([1 2 3], [2 3 4])
[C, ia, ib] = intersect([5 1 3], [3 5 7])
```

## See also

[union](union) · [setdiff](setdiff) · [ismember](ismember)
