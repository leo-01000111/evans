# deval

The solution of an ODE between its steps.

## Syntax

    y = deval(sol, x)
    y = deval(sol, x, idx)

## Description

`sol` is the struct a solver returns when asked for one output. Points outside its interval are an error.

## Example

```matlab
sol = ode45(@(t, y) -y, [0 1], 1);
y = deval(sol, 0.5)
```

## See also

[bvp4c](bvp4c)
