# estim

Luenberger observer gain `L` that puts the estimation-error eigenvalues of `A - L*C` at chosen locations.

## Syntax

    L = estim(sys, p)
    est = estim(sys, L)

## Description

`L = estim(sys, p)` returns the gain of the observer `xhat' = A*xhat + B*u + L*(y - C*xhat)` for the state-space model `sys`, chosen so that the estimation error `x - xhat` decays with the eigenvalues in `p`. `L` has one row per state and one column per output.

`p` must be a row vector with one entry per state, complex entries in conjugate pairs. The gain is computed by [place](place) on the dual pair `(A', C')`, so the same limits apply: on a single-output system the poles must be distinct. The model must be observable, otherwise `estim` stops with an error that lists the hidden modes; check with [isobsv](isobsv).

A common rule of thumb puts the observer poles two to five times faster than the closed-loop poles of the state feedback, so the estimate settles before the controller relies on it. Faster still and the observer amplifies measurement noise; [lqe](lqe) makes that trade-off from noise covariances instead.

`est = estim(sys, L)` with a gain `L`, one row per state and one column per output, returns the estimator as a state-space model, as in MATLAB. Its input is the measured output `y`, and its outputs are the estimate of `y` followed by the estimated states.

MATLAB's `estim` knows only the second form, so a column of numbers is a gain there. In Evans a column whose entries would be stable poles is read as poles, with a warning; write poles as a row to be clear. `estim(sys, L, sensors, known)` stops with an error.

## Example

```matlab
sys = ss([0 1; -2 -3], [0; 1], [1 0], 0);
L = estim(sys, [-10 -11])
eig(sys.A - L*sys.C)
```

## See also

[place](place) · [lqe](lqe) · [kalman](kalman) · [obsv](obsv) · [isobsv](isobsv)
