# random

Random numbers from a distribution.

## Syntax

    r = random(pd)
    r = random(pd, m, n)
    r = random(name, a, b, m, n)

## Description

`random` draws an `m`-by-`n` matrix from a distribution made by [makedist](makedist), or named with its parameters. The numbers are not the ones MATLAB draws from the same seed.

## Example

```matlab
pd = makedist('Exponential', 'mu', 2);
r = random(pd, 1, 5);
```

## See also

[makedist](makedist) · [pdf](pdf)
