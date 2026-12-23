# schur

The Schur decomposition.

## Syntax

    T = schur(A)
    [U, T] = schur(A)
    [U, T] = schur(A, 'complex')

## Description

`A = U*T*U'` with `U` orthogonal. For a real matrix `T` has 2-by-2 blocks for complex pairs, unless `'complex'` is asked for.

## Example

```matlab
[U, T] = schur([1 2; 3 4])
```

## See also

[eig](eig) · [qr](qr)
