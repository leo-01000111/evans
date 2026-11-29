# vecnorm

Norm of each column (or row) of a matrix.

## Syntax

    n = vecnorm(A)
    n = vecnorm(A, p)
    n = vecnorm(A, p, dim)

## Description

`vecnorm(A)` returns the 2-norm of each column of `A`. `p` is the norm type: a positive number or `Inf` (`1` sums the magnitudes, `Inf` takes the largest). `dim` picks the dimension: `vecnorm(A, 2, 2)` gives the norm of each row as a column.

Unlike `norm`, which gives one number for a matrix, `vecnorm` treats each column as its own vector. Without `dim` it works along the first dimension whose size is not 1.

## Example

```matlab
vecnorm([3 4; 6 8])
```

## See also

[rms](rms) · [normalize](normalize)
