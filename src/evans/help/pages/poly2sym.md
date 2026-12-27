# poly2sym

A symbolic polynomial from its coefficients.

## Syntax

    f = poly2sym(p)
    f = poly2sym(p, s)

## Description

`p` holds the coefficients, highest power first. The variable is `x`, or the one given. [sym2poly](sym2poly) goes the other way.

## Example

```matlab
poly2sym([1 2 3])
syms s
poly2sym([1 3 2], s)
```

## See also

[sym2poly](sym2poly) · [coeffs](coeffs) · [poly](poly)
