# diag

Make a diagonal matrix, or read a diagonal.

## Syntax

    D = diag(v)
    D = diag(v, k)
    d = diag(A)
    d = diag(A, k)

## Description

For a vector, `diag(v)` is the square matrix with `v` on its diagonal, handy for the weights of [lqr](lqr). For a matrix, it is the column of its diagonal elements. `k` picks another diagonal: 1 is the one above the main one, -1 the one below.

## Example

```matlab
Q = diag([10 1])
diag([1 2; 3 4])
```

## See also

[eye](eye) · [trace](trace) · [blkdiag](blkdiag) · [lqr](lqr)
