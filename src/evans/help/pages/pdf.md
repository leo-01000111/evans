# pdf

Probability density of a distribution.

## Syntax

    y = pdf(pd, x)
    y = pdf(name, x, a, b)

## Description

`pdf` is the density at each element of `x`, or the probability of `x` for a discrete distribution. `pd` comes from [makedist](makedist); or give the distribution's name, such as `'Normal'` or `'norm'`, and its parameters.

## Example

```matlab
pdf('Normal', 0, 0, 1)
```

## See also

[cdf](cdf) · [makedist](makedist) · [normpdf](normpdf)
