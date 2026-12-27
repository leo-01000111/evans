# compan

Companion matrix of a polynomial.

## Syntax

    A = compan(p)

## Description

The matrix whose eigenvalues are the roots of the polynomial with the coefficients `p`, highest power first.

## Example

```matlab
A = compan([1 3 2]);
eig(A)
```

## See also

[roots](roots) · [eig](eig) · [poly](poly)
