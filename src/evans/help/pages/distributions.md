# distributions

Densities, probabilities, quantiles and random numbers of the common distributions.

## Syntax

    y = <name>pdf(x, ...)
    p = <name>cdf(x, ...)
    x = <name>inv(p, ...)
    r = <name>rnd(..., m, n)

## Description

The first part of the name picks the distribution, the end what is computed:

- `pdf`: the density at `x`, or the probability of `x` for whole-number distributions
- `cdf`: the probability of a value up to `x`
- `inv`: the value with probability `p` below it
- `rnd`: random numbers, `m` by `n`

The names and their parameters:

- `norm`: mean, standard deviation
- `logn`: mean and standard deviation of the logarithm
- `unif`: lowest, highest value
- `exp`: mean
- `gam`: shape, scale
- `wbl`: scale, shape
- `rayl`: scale
- `beta`: the two shapes
- `t`: degrees of freedom
- `chi2`: degrees of freedom
- `f`: degrees of freedom above, below
- `bino`: number of trials, probability of success
- `poiss`: mean
- `geo`: probability of success; counts the failures before it
- `unid`: largest value, from 1

So `expcdf(1, 2)` is the probability that a wait with mean 2 is at most 1. The mean of `exp` is not the rate, which is one over it.

## Example

```matlab
expcdf(1, 2)
tinv(0.975, 5)
binopdf(2, 5, 0.5)
size(poissrnd(3, 2, 4))
```

## See also

[normcdf](normcdf) · [normpdf](normpdf) · [norminv](norminv) · [pdf](pdf) · [cdf](cdf) · [icdf](icdf)
