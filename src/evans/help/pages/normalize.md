# normalize

Normalise the data along a dimension.

## Syntax

    N = normalize(A)
    N = normalize(A, dim)
    N = normalize(A, method)
    N = normalize(A, method, param)
    N = normalize(A, dim, method, ...)

## Description

`normalize(A)` returns the z-scores of `A`: each column (or a row vector) centred on its mean and divided by its sample standard deviation. `dim` picks the dimension.

`method` is one of:

- `'zscore'`: centre and scale by the standard deviation (the default).
- `'range'`: map the smallest value to 0 and the largest to 1; `normalize(A, 'range', [a b])` maps them to `a` and `b`.
- `'center'`: subtract the mean.
- `'scale'`: divide by the standard deviation.
- `'norm'`: divide by the 2-norm, or by the `p`-norm with `normalize(A, 'norm', p)`.

A constant column has a zero deviation or range, so its z-score and range results are `NaN` (0/0). The other methods of MATLAB (`'robust'`, `'medianiqr'`, `'first'`, `'zscore'` with `'robust'`) are not supported.

## Example

```matlab
normalize([1 2 3 4])
normalize([1 2; 3 6], 'range')
```

## See also

[rescale](rescale) · [vecnorm](vecnorm) · [mean](mean)
