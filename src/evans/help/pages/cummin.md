# cummin

Running minimum of a vector, or down each column of a matrix.

## Syntax

    M = cummin(A)
    M = cummin(A, dim)
    M = cummin(..., direction)

## Description

`cummin(A)` returns an array the size of `A` whose `k`-th element is the smallest of the first `k` elements along the working dimension: down the columns of a matrix, along a vector. `dim` picks the dimension.

`direction` is `'forward'` (the default) or `'reverse'`. `NaN` is skipped: a leading `NaN` stays `NaN` until the first number arrives.

## Example

```matlab
cummin([4 2 NaN 1; 3 5 1 0], 2)
```

## See also

[cummax](cummax) · [min](min) · [cumsum](cumsum)
