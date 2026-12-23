# fcontour

Contour lines of a function of two variables.

## Syntax

    fcontour(f)
    fcontour(f, [xmin xmax ymin ymax])
    fcontour(..., 'Fill', 'on')

## Description

`f` is a function handle or a symbolic expression. The default range is -5 to 5.

## Example

```matlab
fcontour(@(x, y) x.^2 - y.^2, [-2 2])
```

## See also

[contour](contour) · [fsurf](fsurf) · [fimplicit](fimplicit)
