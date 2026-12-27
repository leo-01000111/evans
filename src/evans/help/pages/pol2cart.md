# pol2cart

Polar or cylindrical to Cartesian coordinates.

## Syntax

    [x, y] = pol2cart(theta, rho)
    [x, y, z] = pol2cart(theta, rho, z)

## Description

`theta` is the angle from the x axis in radians and `rho` the distance from the origin. The inputs may be arrays of the same size, or numbers.

## Example

```matlab
[x, y] = pol2cart(pi/4, 2)
```

## See also

[cart2pol](cart2pol) · [cart2sph](cart2sph) · [sph2cart](sph2cart) · [deg2rad](deg2rad)
