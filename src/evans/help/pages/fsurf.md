# fsurf

A surface from a function of two variables.

## Syntax

    fsurf(f)
    fsurf(f, [xmin xmax ymin ymax])
    fsurf(fx, fy, fz, range)

## Description

`f` is a function handle or a symbolic expression. Three functions make a parametric surface. `fmesh` draws only the lines.

## Example

```matlab
fsurf(@(x, y) sin(x).*cos(y))
```

## See also

[surf](surf) · [fcontour](fcontour)
