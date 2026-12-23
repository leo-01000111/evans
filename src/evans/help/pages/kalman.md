# kalman

Steady-state Kalman filter gain for a state-space model with process and measurement noise.

## Syntax

    [kest, L, P] = kalman(sys, Qn, Rn)
    [kest, L, P] = kalman(sys, Qn, Rn, Nn)
    [kest, L, P] = kalman(sys)

## Description

`[kest, L, P] = kalman(sys, Qn, Rn)` designs the steady-state Kalman filter for the continuous-time state-space model `sys`, as MATLAB does. The last `size(Qn,1)` inputs of `sys` are the process noise `w`, with covariance `Qn`; the inputs before them are the known inputs `u`. The model is `x' = A*x + Bu*u + G*w`, `y = C*x + Du*u + H*w + v`, with `Rn` the covariance of the measurement noise `v` (one row per output; a scalar multiplies the identity). So for `sys = ss(A, [B B], C, 0)` and a scalar `Qn`, the first input is the control and the second the disturbance. With neither `Qn` nor `Rn`, every input is noise and both are the identity.

`Nn` is the cross-covariance of `w` and `v`, one row per noise input and one column per output; the default is zero. MATLAB's choice of sensors and known inputs by index is not supported.

- `kest` is a state-space model of the estimator. Its inputs are `[u; y]` (the known inputs, then the measurement), its outputs `[yhat; xhat]`, and `A - L*C` is its state matrix.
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
