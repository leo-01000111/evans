# bvp4c

Solve a boundary value problem.

## Syntax

    solinit = bvpinit(x, yinit)
    sol = bvp4c(odefun, bcfun, solinit)

## Description

`odefun(x, y)` gives the derivatives as a column, and `bcfun(ya, yb)` what must be 0 at the two ends. `sol.x` and `sol.y` hold the solution, and `deval(sol, x)` its values in between.

## Example

```matlab
solinit = bvpinit(linspace(0, 1, 5), [0 0]);
sol = bvp4c(@(x, y) [y(2); -y(1)], @(a, b) [a(1); b(1)-1], solinit);
y = deval(sol, 0.5)
```

## See also

[deval](deval)
