# heaviside

The unit step.

## Syntax

    y = heaviside(t)

## Description

`heaviside(t)` is 0 before `t = 0`, 1 after it and 0.5 at 0, for numbers and symbolic expressions. Products of two steps make a pulse.

## Example

```matlab
heaviside([-1 0 2])
syms t s
laplace(heaviside(t - 2), t, s)
```

## See also

[dirac](dirac) · [laplace](laplace) · [step](step)
