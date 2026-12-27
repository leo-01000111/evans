# setxor

The values that are in exactly one of two sets.

## Syntax

    C = setxor(A, B)
    C = setxor(A, B, 'stable')
    C = setxor(A, B, 'rows')
    [C, ia, ib] = setxor(...)

## Description

`setxor(A, B)` is every value that is in `A` or in `B` but not in both, once, sorted. `A` and `B` may be numeric, logical or char arrays, or cell arrays of character vectors. The result is a row when both inputs are rows, otherwise a column. With `'stable'` the values keep the order they first appear in, `A` before `B`. With `'rows'` the members of the sets are whole rows of two matrices with as many columns. `ia` and `ib` are column vectors of indices: `C` holds `A(ia)` and `B(ib)`.

## Example

```matlab
setxor([5 1 3], [3 4])
setxor([1 2; 3 4], [3 4; 5 6], 'rows')
```

## See also

[union](union) · [intersect](intersect) · [setdiff](setdiff) · [ismember](ismember)
