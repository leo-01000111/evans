# griddedInterpolant

A function that interpolates samples on a grid.

## Syntax

    F = griddedInterpolant(x, v)
    F = griddedInterpolant({x, y}, V, method, extrapolation)
    vq = F(xq)

## Description

`method` is `'linear'` (the default), `'nearest'` or `'spline'`, and for one variable also `'pchip'`, `'cubic'` and `'makima'`. `extrapolation` is one of those, or `'none'` for NaN outside the grid.

## Example

```matlab
F = griddedInterpolant([1 2 3], [10 20 40]);
v = F(2.5)
```

## See also

[scatteredInterpolant](scatteredInterpolant)
