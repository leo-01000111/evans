# atan2

The angle of the point (x, y), in the right quadrant.

## Syntax

    a = atan2(y, x)

## Description

`atan2(y, x)` is the angle from the positive x-axis to the point, from `-pi` to `pi`. Mind the order: `y` comes first. `atan(y/x)` cannot tell opposite quadrants apart.

## Example

```matlab
atan2(1, -1)
rad2deg(atan2(1, -1))
```

The angle is 135 degrees; `atan(1/-1)` would give -45.

## See also

[atan](atan) · [rad2deg](rad2deg) · [cart2pol](cart2pol)
