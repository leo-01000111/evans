# topkrows

The largest rows of a matrix, in order.

## Syntax

    B = topkrows(A, k)

## Description

`topkrows(A, k)` is the first `k` rows of `A` sorted from the largest down. Rows are compared by the first column, then by the second, and so on.

## Example

```matlab
topkrows([3 1; 1 2; 2 9], 2)
```

## See also

[sortrows](sortrows) · [maxk](maxk)
