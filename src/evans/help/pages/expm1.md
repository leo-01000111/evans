# expm1

Exponential minus one, accurate for small x.

## Syntax

    y = expm1(x)

## Description

`expm1(x)` is `exp(x) - 1`, computed so that a tiny `x` keeps its digits: `expm1(1e-10)` is `1.0000e-10`, where `exp(1e-10) - 1` loses most of them.

## Example

```matlab
expm1(1e-10)
```

## See also

[log1p](log1p) · [exp](exp)
