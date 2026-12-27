# ode15s

Solve a stiff differential equation.

## Syntax

    [t, y] = ode15s(f, tspan, y0)
    [t, y] = ode15s(f, tspan, y0, options)

## Description

The arguments and results are those of [ode45](ode45). Use it when `ode45` takes very many steps: a stiff problem has a fast part that has long died out and a slow part you want to follow. A `Jacobian` given with [odeset](odeset) makes it faster.

## Example

```matlab
f = @(t, y) -1000*(y - cos(t));
[t, y] = ode15s(f, [0 1], 0);
numel(t)
```

`ode45` returns more than a thousand points for the same problem.

## See also

[ode45](ode45) · [odeset](odeset)
