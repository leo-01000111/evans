# range

Difference between the largest and smallest value.

## Syntax

    r = range(A)
    r = range(A, dim)
    r = range(A, 'all')

## Description

`range(A)` is `max(A) - min(A)` along the working dimension: down each column of a matrix, along a vector. `dim` picks the dimension; `'all'` or a vector of dimensions such as `[1 2]` reduces several at once. `NaN` values are ignored.

## Example

```matlab
range([1 5 3; 4 2 9])
```

## See also

[bounds](bounds) · [max](max) · [min](min)
