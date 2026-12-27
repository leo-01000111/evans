# cart2sph

Cartesian to spherical coordinates.

## Syntax

    [az, el, r] = cart2sph(x, y, z)

## Description

`az` is the angle in the x-y plane from the x axis, `el` the angle up from that plane, both in radians, and `r` the distance from the origin.

## Example

```matlab
[az, el, r] = cart2sph(1, 1, 1)
```

## See also

[sph2cart](sph2cart) · [cart2pol](cart2pol) · [pol2cart](pol2cart)
