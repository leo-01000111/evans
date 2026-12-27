# hess

The Hessenberg form of a matrix.

## Syntax

    H = hess(A)
    [P, H] = hess(A)

## Description

`H` is zero below the first subdiagonal and has the eigenvalues of `A`; `P` is orthogonal and `A = P*H*P'`. It is the first step of most eigenvalue methods.

## Example

```matlab
A = [1 2 3; 4 5 6; 7 8 10];
[P, H] = hess(A)
```

## See also

[schur](schur) · [eig](eig) · [qr](qr)
