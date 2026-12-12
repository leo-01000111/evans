# kalman

Steady-state Kalman filter gain for a state-space model with process and measurement noise.

## Syntax

    [kest, L, P] = kalman(sys, Qn, Rn)
    [kest, L, P] = kalman(sys)

## Description

`[kest, L, P] = kalman(sys, Qn, Rn)` designs the steady-state Kalman filter for the continuous-time state-space model `sys`, as MATLAB does. The model is `x' = A*x + B*w`, `y = C*x + v`: `Qn` is the covariance of the process noise `w` (one row and column per input of `sys`, so `B*Qn*B'` acts on the state), `Rn` that of the measurement noise `v` (one per output). Scalars multiply the identity; with neither, both are the identity.

- `kest` is a state-space model of the estimator. Its input is the measurement `y`, its outputs are `[yhat; xhat]`, and `A - L*C` is its state matrix.
- `L` is the Kalman gain, `P` the steady-state error covariance.

Discrete-time models are refused for now; use [lqe](lqe), which takes them. [lqe](lqe) also gives the gain, covariance and error eigenvalues without building a model.

## Example

```matlab
sys = ss([0 1; -2 -3], [0; 1], [1 0], 0);
[kest, L, P] = kalman(sys, 1, 0.01);
L
eig(kest.A)
```

## See also

[lqe](lqe) · [estim](estim) · [lqr](lqr) · [isobsv](isobsv)
