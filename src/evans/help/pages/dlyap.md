# dlyap

Solve a discrete Lyapunov equation.

## Syntax

    X = dlyap(A, Q)

## Description

The solution of `A*X*A' - X + Q = 0`.

## Example

```matlab
X = dlyap([0.5 0; 0 0.2], eye(2))
```

## See also

[lyap](lyap)
