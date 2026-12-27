# pdist

Distances between points.

## Syntax

    d = pdist(X)
    d = pdist(X, 'cityblock')

## Description

Each row of `X` is a point. `d` is a row with the distance of every pair; [squareform](squareform) turns it into a matrix.

## Example

```matlab
squareform(pdist([0 0; 3 4; 6 8]))
```

## See also

[pdist2](pdist2) · [squareform](squareform) · [norm](norm)
