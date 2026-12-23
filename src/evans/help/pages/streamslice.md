# streamslice

Streamlines of a flow, evenly spread.

## Syntax

    streamslice(X, Y, U, V)
    streamslice(X, Y, U, V, density)

## Description

`U` and `V` are the components on the grid. `streamline(X, Y, U, V, sx, sy)` draws the lines through given points.

## Example

```matlab
[X, Y] = meshgrid(-2:0.5:2);
streamslice(X, Y, -Y, X)
```

## See also

[quiver](quiver)
