# tand

Tangent of an angle in degrees.

## Syntax

    y = tand(x)

## Description

`tand(x)` is the tangent of `x` degrees. It is exact at multiples of 90 degrees: `tand(180)` is 0, `tand(90)` is `Inf` and `tand(270)` is `-Inf`. `x` must be real.

## Example

```matlab
tand([0 45 90 135])
```

## See also

[sind](sind) · [cosd](cosd)
