# coeffs

The coefficients of a polynomial.

## Syntax

    c = coeffs(p, x)
    [c, t] = coeffs(p, x)
    c = coeffs(p, x, 'All')

## Description

`c` alone starts with the lowest power and leaves out zeros. With `t`, or with `'All'`, the highest power comes first.

## Example

```matlab
syms x
[c, t] = coeffs(16*x^2 + 19*x + 11, x)
```

## See also

[sym2poly](sym2poly)
