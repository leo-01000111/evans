# normest

An estimate of a matrix's 2-norm.

## Syntax

    n = normest(S)
    n = normest(S, tol)
    [n, count] = normest(...)

## Description

`normest(S)` estimates the largest singular value of `S` by power iteration, to a relative tolerance of `1e-6`, or `tol` when it is given. It suits large sparse matrices, where `norm` is costly. `count` is the number of iterations it took.

## Example

```matlab
n = normest(magic(4))
norm(magic(4))
```

## See also

[svd](svd) · [cond](cond)
