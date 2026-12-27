# setdiff

The values of one set that are not in another.

## Syntax

    C = setdiff(A, B)
    C = setdiff(A, B, 'stable')
    C = setdiff(A, B, 'rows')
    [C, ia] = setdiff(...)

## Description

`setdiff(A, B)` is every value of `A` that is not in `B`, once, sorted. `A` and `B` may be numeric, logical or char arrays, or cell arrays of character vectors. The result is a row when `A` is a row, otherwise a column. With `'stable'` the values keep their order in `A`. `ia` is a column vector of indices with `C = A(ia)`. With `'rows'` the members of the sets are whole rows of two matrices with as many columns, and `C = A(ia,:)` gives them back.

## Example

```matlab
setdiff([5 1 3], 1)
setdiff({'a', 'b', 'c'}, {'b'})
```

## See also

[union](union) · [intersect](intersect) · [ismember](ismember)
