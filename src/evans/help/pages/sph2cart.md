# sph2cart

Spherical to Cartesian coordinates.

## Syntax

    [x, y, z] = sph2cart(az, el, r)

## Description

`az` is the angle in the x-y plane from the x axis and `el` the angle up from that plane, both in radians; `r` is the distance from the origin.

## Example

```matlab
[x, y, z] = sph2cart(pi/4, 0, 1)
```

## See also

[cart2sph](cart2sph) · [pol2cart](pol2cart) · [cart2pol](cart2pol)
