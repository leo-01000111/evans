# lyap

Solve a continuous Lyapunov or Sylvester equation.

## Syntax

    X = lyap(A, Q)
    X = lyap(A, B, C)

## Description

`lyap(A, Q)` solves `A*X + X*A' + Q = 0`, and `lyap(A, B, C)` solves `A*X + X*B + C = 0`. For a stable `A` and a positive definite `Q` the solution is positive definite. `dlyap(A, Q)` is the discrete one.

## Example

```matlab
A = [0 1; -2 -3];
P = lyap(A', eye(2))
```

## See also

[dlyap](dlyap) · [gram](gram) · [care](care)
