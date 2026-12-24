# gallery

Test matrices.

## Syntax

    A = gallery('tridiag', n)
    A = gallery('tridiag', n, c, d, e)
    A = gallery('tridiag', c, d, e)
    A = gallery('minij', n)

## Description

`gallery('tridiag', ...)` is a sparse tridiagonal matrix: `c` below the diagonal, `d` on it and `e` above. With only `n` it has 2 on the diagonal and -1 beside it. `c`, `d` and `e` may be vectors, `c` and `e` one element shorter than `d`.

`gallery('minij', n)` has `min(i, j)` at row `i`, column `j`. Evans does not have the other families.

## Example

```matlab
A = gallery('tridiag', 5);
full(A)
```

## See also

[spdiags](spdiags) · [toeplitz](toeplitz) · [magic](magic)
