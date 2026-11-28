# covar

Output and state covariance of a system driven by white noise.

## Syntax

    P = covar(sys, W)
    [P, Q] = covar(sys, W)

## Description

`covar(sys, W)` is the steady-state covariance `P` of the output of the LTI model `sys` when its inputs are white noise of intensity `W`, a square matrix with one row and column per input. `Q` is the covariance of the states. For a continuous model `Q` solves the Lyapunov equation `A*Q + Q*A' + B*W*B' = 0` and `P = C*Q*C'`; for a discrete one `A*Q*A' - Q + B*W*B' = 0` and `P = C*Q*C' + D*W*D'`. An unstable model, or a continuous one with a feedthrough `D`, has an infinite covariance, so the answer is `Inf`.

## Example

```matlab
P = covar(ss(-1, 1, 1, 0), 1)
[P, Q] = covar(tf(1, [1 2 1]), 1)
```

## See also

[ss](ss) · [gram](gram)
