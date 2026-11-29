# cummax

Running maximum of a vector, or down each column of a matrix.

## Syntax

    M = cummax(A)
    M = cummax(A, dim)
    M = cummax(..., direction)

## Description

`cummax(A)` returns an array the size of `A` whose `k`-th element is the largest of the first `k` elements along the working dimension: down the columns of a matrix, along a vector. `dim` picks the dimension.

`direction` is `'forward'` (the default) or `'reverse'`; the reverse one runs from the end back. `NaN` is skipped: a leading `NaN` stays `NaN` until the first number arrives.

## Example

```matlab
cummax([1 3 2 5 4])
```

## See also

[cummin](cummin) · [max](max) · [cumsum](cumsum)
