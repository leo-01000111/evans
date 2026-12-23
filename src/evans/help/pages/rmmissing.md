# rmmissing

Drop missing elements, or the rows that hold one.

## Syntax

    B = rmmissing(A)
    B = rmmissing(A, dim)

## Description

For a matrix or table whole rows go, or whole columns with `dim` 2.

## Example

```matlab
B = rmmissing([1 2; NaN 3])
```

## See also

[ismissing](ismissing) · [fillmissing](fillmissing)
