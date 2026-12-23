# dlqr

The linear-quadratic regulator of a discrete system.

## Syntax

    K = dlqr(A, B, Q, R)
    [K, S, e] = dlqr(A, B, Q, R, N)

## Description

`u = -K*x` minimises the sum of `x'*Q*x + u'*R*u + 2*x'*N*u`. `S` solves the Riccati equation and `e` holds the closed-loop poles.

## Example

```matlab
K = dlqr([1 0.1; 0 1], [0; 0.1], eye(2), 1)
```

## See also

[lqr](lqr) · [dare](dare)
