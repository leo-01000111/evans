# pdist2

Distances between two sets of points.

## Syntax

    D = pdist2(X, Y)

## Description

Each row is a point. `D(i, j)` is the distance from row `i` of `X` to row `j` of `Y`.

## Example

```matlab
pdist2([0 0; 1 1], [3 4])
```

## See also

[pdist](pdist) · [norm](norm) · [min](min)
