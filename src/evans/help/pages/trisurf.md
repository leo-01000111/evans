# trisurf

A surface made of triangles.

## Syntax

    trisurf(T, x, y, z)

## Description

Each row of `T` holds the numbers of three points. `delaunay(x, y)` makes such a list. `trimesh` draws the edges only and `triplot(T, x, y)` the triangles in the plane.

## Example

```matlab
[x, y] = meshgrid(0:3);
T = delaunay(x(:), y(:));
trisurf(T, x(:), y(:), x(:).^2)
```

## See also

[surf](surf)
