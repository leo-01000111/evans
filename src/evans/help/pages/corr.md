# corr

The correlation between columns.

## Syntax

    r = corr(x, y)
    R = corr(X)

## Description

`corr(x, y)` is from -1 to 1 for two columns; `corr(X)` compares each column of `X` with every other.

## Example

```matlab
corr([1 2 3 4]', [1 3 2 5]')
```

## See also

[corrcoef](corrcoef) · [cov](cov) · [polyfit](polyfit)
