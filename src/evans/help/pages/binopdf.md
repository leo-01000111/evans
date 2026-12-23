# binopdf

Probabilities of the binomial distribution.

## Syntax

    p = binopdf(k, n, prob)

## Description

Every distribution has four functions: `pdf` the density or probability, `cdf` the cumulative probability, `inv` its inverse and `rnd` random numbers. The names are `bino`, `poiss`, `geo`, `unid`, `unif`, `exp`, `norm`, `logn`, `gam`, `beta`, `wbl`, `rayl`, `chi2`, `t` and `f`, so `chi2inv` and `exprnd` exist too.

## Example

```matlab
p = binopdf(2, 5, 0.5)
q = chi2inv(0.95, 3)
```

## See also

[normpdf](normpdf)
