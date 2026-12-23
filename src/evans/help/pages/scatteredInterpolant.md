# scatteredInterpolant

A function that interpolates samples at scattered points.

## Syntax

    F = scatteredInterpolant(x, y, v)
    F = scatteredInterpolant(x, y, v, method, extrapolation)
    vq = F(xq, yq)

## Description

`method` is `'linear'` or `'nearest'`. Evans does not extrapolate linearly: points outside the samples are an error unless `extrapolation` is `'nearest'` or `'none'`.

## Example

```matlab
F = scatteredInterpolant([0; 1; 0; 1], [0; 0; 1; 1], [0; 1; 1; 2]);
v = F(0.5, 0.25)
```

## See also

[griddedInterpolant](griddedInterpolant)
