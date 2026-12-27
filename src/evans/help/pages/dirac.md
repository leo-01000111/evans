# dirac

The unit impulse.

## Syntax

    y = dirac(t)

## Description

`dirac(t)` is 0 everywhere but at `t = 0`, where it is `Inf`, and its integral over 0 is 1. It is the derivative of [heaviside](heaviside).

## Example

```matlab
syms t s
laplace(dirac(t), t, s)
int(dirac(t - 1)*t^2, t, 0, 3)
```

## See also

[heaviside](heaviside) · [laplace](laplace) · [impulse](impulse)
