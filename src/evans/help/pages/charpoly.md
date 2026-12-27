# charpoly

The characteristic polynomial of a matrix.

## Syntax

    p = charpoly(A)
    p = charpoly(A, var)

## Description

`charpoly(A)` is the row of coefficients of `det(s*I - A)`, highest power first; its roots are the eigenvalues of `A`. With a symbolic variable `var` the answer is the polynomial itself.

## Example

```matlab
A = [0 1; -2 -3];
charpoly(A)
roots(charpoly(A))
```

## See also

[poly](poly) · [eig](eig) · [det](det) · [roots](roots)
