# symsum

The sum of a series.

## Syntax

    S = symsum(f, k, a, b)

## Description

Without bounds the result is the indefinite sum. `symprod` multiplies instead.

## Example

```matlab
syms k
S = symsum(k^2, k, 1, 10)
```

## See also

[int](int)
