# eig

Eigenvalues and eigenvectors of a square matrix, or the poles of a model.

## Syntax

    e = eig(A)
    [V, D] = eig(A)
    e = eig(A, B)
    [V, D] = eig(A, B)
    [V, d] = eig(..., 'vector')
    e = eig(sys)

## Description

`eig(A)` returns the eigenvalues of the square matrix `A` as a column vector. For a state matrix these are the poles of the system: all with negative real part means the system is asymptotically stable.

`[V, D] = eig(A)` returns the eigenvectors as the columns of `V` and the eigenvalues on the diagonal of `D`, so that `A*V = V*D` up to rounding. Each eigenvector has unit length. The eigenvalues of a symmetric (or Hermitian) matrix are real and in ascending order, as MATLAB gives them.

`eig(sys)` with a `tf`, `zpk` or `ss` model returns its poles as a column vector, the same as [pole](pole).

`eig(A, B)` solves `A*v = lambda*B*v`, such as `eig(K, M)` for the vibrations of a structure with stiffness `K` and mass `M`: the square roots of the eigenvalues are its natural frequencies in rad/s. When `A` is symmetric and `B` is symmetric, positive definite and not nearly singular, the eigenvalues are in ascending order and `V'*B*V` is the identity. Otherwise the biggest entry of each vector is 1, and a singular `B` gives eigenvalues of `Inf`. With symbols, `B` must be invertible.

`'vector'` returns the eigenvalues as a column in place of the diagonal matrix `D`, and `'matrix'` the other way round. A non-square matrix is an error.

## Example

```matlab
A = [0 1; -5 -2];
e = eig(A)
[V, D] = eig(A);
real(e) < 0
```

## See also

[pole](pole) · [damp](damp) · [isstable](isstable) · [poly](poly) · [ss](ss) · [det](det)
