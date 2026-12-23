# sphere

The points of a unit sphere.

## Syntax

    [X, Y, Z] = sphere(n)
    sphere

## Description

Without outputs it is drawn. `cylinder(r, n)` and `ellipsoid(xc, yc, zc, xr, yr, zr)` work the same way.

## Example

```matlab
[X, Y, Z] = sphere(20);
surf(X, Y, Z)
axis equal
```

## See also

[surf](surf)
