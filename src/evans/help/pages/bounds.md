# bounds

Smallest and largest value together.

## Syntax

    [lo, hi] = bounds(A)
    [lo, hi] = bounds(A, dim)
    [lo, hi] = bounds(A, 'all')

## Description

`[lo, hi] = bounds(A)` returns `min(A)` and `max(A)` along the working dimension: down each column of a matrix, along a vector. `dim` picks the dimension; `'all'` or a vector of dimensions reduces several at once. `NaN` values are ignored.

## Example

```matlab
[lo, hi] = bounds([4 NaN 1 9])
```

## See also

[min](min) · [max](max) · [range](range)
