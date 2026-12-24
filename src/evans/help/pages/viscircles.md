# viscircles

Draw circles on a plot.

## Syntax

    viscircles(centers, radii)
    viscircles(centers, radii, 'Color', c)
    h = viscircles(...)

## Description

`viscircles` adds a circle for each row `[x y]` of `centers` to the current axes. They are red and 2 points wide unless `'Color'` and `'LineWidth'` say otherwise.

## Example

```matlab
viscircles([0 0; 3 1], [1 2])
axis equal
```

## See also

[line](line) · [plot](plot)
