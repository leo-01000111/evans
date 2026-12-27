# squareform

Pair distances as a matrix, and back.

## Syntax

    D = squareform(d)
    d = squareform(D)

## Description

`d` is the row that [pdist](pdist) gives; `D` is symmetric with zeros on the diagonal.

## Example

```matlab
squareform([1 2 3])
```

## See also

[pdist](pdist) · [pdist2](pdist2)
