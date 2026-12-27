# trigonometry

Every trigonometric function, and how the names are built.

## Syntax

    sin  cos  tan  sec  csc  cot

## Description

The names take these parts:

- `a` in front is the inverse: `asin`, `acot`
- `d` at the end works in degrees: `sind`, `cosd`, `asind`, `atand`, `secd`, `acotd`
- `h` at the end is hyperbolic: `sinh`, `coth`, `asinh`, `asech`
- `sinpi(x)` and `cospi(x)` are `sin(pi*x)` and `cos(pi*x)`, exact at whole and half numbers

`atan2d(y, x)` is the angle of the point (x, y) in degrees, from -180 to 180. Without `d` angles are in radians. An inverse outside its range, such as `asin(2)`, gives a complex number.

## Example

```matlab
sind(30)
atan2d(1, -1)
cospi(0.5)
acoth(2)
```

## See also

[sin](sin) · [atan2](atan2) · [sind](sind) · [deg2rad](deg2rad) · [rad2deg](rad2deg) · [hypot](hypot)
