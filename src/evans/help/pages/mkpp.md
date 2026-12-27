# mkpp

A piecewise polynomial from its parts.

## Syntax

    pp = mkpp(breaks, coefs)

## Description

Row `k` of `coefs` holds the polynomial between `breaks(k)` and `breaks(k+1)`, highest power first, in `x - breaks(k)`. [ppval](ppval) works out its values.

## Example

```matlab
pp = mkpp([0 1 2], [1 0; -1 1]);
ppval(pp, [0.5 1.5])
```

## See also

[ppval](ppval) · [unmkpp](unmkpp) · [spline](spline)
