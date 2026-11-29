# log1p

Natural logarithm of 1 + x, accurate for small x.

## Syntax

    y = log1p(x)

## Description

`log1p(x)` is `log(1 + x)`, computed so that a tiny `x` keeps its digits. For `x < -1` the answer is complex.

## Example

```matlab
log1p(1e-10)
```

## See also

[expm1](expm1)
