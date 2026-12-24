# icdf

Inverse of the cumulative probability.

## Syntax

    y = icdf(pd, p)
    y = icdf(name, p, a, b)

## Description

`icdf` is the value whose cumulative probability is each element of `p`. `pd` comes from [makedist](makedist); or give the distribution's name, such as `'Normal'` or `'norm'`, and its parameters.

## Example

```matlab
icdf('Normal', 0.975, 0, 1)
```

## See also

[cdf](cdf) · [makedist](makedist) · [norminv](norminv)
