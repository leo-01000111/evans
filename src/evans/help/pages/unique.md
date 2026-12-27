# unique

The different values, sorted.

## Syntax

    C = unique(A)
    [C, ia, ic] = unique(A)
    C = unique(A, 'stable')
    C = unique(A, 'rows')

## Description

`C` holds each value of `A` once, in increasing order. `ia` and `ic` say where they are: `C` equals `A(ia)` and `A` equals `C(ic)`. `'stable'` keeps the order of first appearance and `'rows'` compares whole rows. A cell array of text works too.

## Example

```matlab
[C, ia, ic] = unique([3 1 3 2])
```

## See also

[sort](sort) · [ismember](ismember) · [intersect](intersect)
