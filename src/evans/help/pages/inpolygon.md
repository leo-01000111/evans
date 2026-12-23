# inpolygon

Which points lie inside a polygon.

## Syntax

    in = inpolygon(xq, yq, xv, yv)
    [in, on] = inpolygon(...)

## Description

Points on the edge count as inside, and `on` marks them.

## Example

```matlab
in = inpolygon([0.5 2], [0.5 2], [0 1 1 0], [0 0 1 1])
```

## See also

[polyarea](polyarea)
