# kron

Kronecker product.

## Syntax

    K = kron(A, B)

## Description

Every element of `A` times the whole of `B`: a `m`-by-`n` and a `p`-by-`q` matrix give a `m*p`-by-`n*q` one.

## Example

```matlab
kron([1 2; 3 4], eye(2))
```

## See also

[repmat](repmat) · [blkdiag](blkdiag)
