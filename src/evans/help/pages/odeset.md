# odeset

Options for the differential equation solvers.

## Syntax

    options = odeset('Name', value, ...)
    options = odeset(old, 'Name', value, ...)

## Description

The options go in as the fourth argument of [ode45](ode45) and its relatives. The usual ones are `RelTol` (default `1e-3`), `AbsTol` (default `1e-6`) and `MaxStep`; tighten the first two when a solution looks rough. `Events` stops at a condition, `Mass` and `Jacobian` are for stiff problems. The [ode45](ode45) page says which ones Evans reads. The second form changes some options of an earlier set.

## Example

```matlab
options = odeset('RelTol', 1e-8, 'AbsTol', 1e-10);
[t, y] = ode45(@(t, y) -y, [0 1], 1, options);
y(end) - exp(-1)
```

## See also

[ode45](ode45) · [ode15s](ode15s) · [optimset](optimset)
