# makedist

A probability distribution object.

## Syntax

    pd = makedist(name)
    pd = makedist(name, 'param', value, ...)

## Description

`makedist` makes a distribution to use with [pdf](pdf), [cdf](cdf), [icdf](icdf) and [random](random). The names and their parameters:

- `'Normal'`: `mu`, `sigma`
- `'Gamma'`: `a`, `b`
- `'Exponential'`: `mu`
- `'Uniform'`: `Lower`, `Upper`
- `'Binomial'`: `N`, `p`
- `'Poisson'`: `lambda`
- `'Beta'`: `a`, `b`
- `'Lognormal'`: `mu`, `sigma`
- `'Weibull'`: `A`, `B`
- `'Rayleigh'`: `B`

A parameter is read as `pd.mu`. Fitting a distribution to data is not supported.

## Example

```matlab
pd = makedist('Normal', 'mu', 10, 'sigma', 2);
pdf(pd, 10)
x = random(pd, 1, 5);
```

## See also

[pdf](pdf) · [cdf](cdf) · [icdf](icdf) · [random](random)
