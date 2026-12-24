# cdf

Cumulative probability of a distribution.

## Syntax

    y = cdf(pd, x)
    y = cdf(name, x, a, b)
    y = cdf(..., 'upper')

## Description

`cdf` is the probability of a value up to each element of `x`; with `'upper'`, of a larger one. `pd` comes from [makedist](makedist); or give the distribution's name, such as `'Normal'` or `'norm'`, and its parameters.

## Example

```matlab
cdf('Normal', 1.96, 0, 1)
```

## See also

[pdf](pdf) · [icdf](icdf) · [normcdf](normcdf)
