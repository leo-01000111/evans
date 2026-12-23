# vpasolve

Solve equations numerically.

## Syntax

    s = vpasolve(eqn, x)
    s = vpasolve(eqn, x, x0)
    s = vpasolve(eqn, x, [a b])

## Description

All roots of a polynomial, one root of anything else: the one near `x0`, or between `a` and `b`.

## Example

```matlab
syms x
s = vpasolve(cos(x) == x, x)
```

## See also

[solve](solve)
