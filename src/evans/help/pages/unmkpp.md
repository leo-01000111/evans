# unmkpp

The parts of a piecewise polynomial.

## Syntax

    [breaks, coefs, L, order] = unmkpp(pp)

## Description

`pp` comes from [mkpp](mkpp) or [spline](spline).

## Example

```matlab
pp = spline(0:3, [0 1 8 27]);
[breaks, coefs] = unmkpp(pp)
```

## See also

[mkpp](mkpp) · [ppval](ppval) · [spline](spline)
