# reg

The regulator made of a state feedback and an observer.

## Syntax

    rsys = reg(sys, K, L)

## Description

`K` is the state feedback gain, from [place](place) or [lqr](lqr), and `L` the observer gain, from [kalman](kalman) or from `place(A', C', poles)'`. `rsys` goes from the measured output `y` to the control `u = -K*x`, with `x` estimated by the observer.

The minus sign is already inside, so the loop is closed with positive feedback: `feedback(sys, rsys, +1)`. Its poles are those of the state feedback and those of the observer together.

## Example

```matlab
A = [0 1; 0 0]; B = [0; 1]; C = [1 0];
P = ss(A, B, C, 0);
K = place(A, B, [-1+1i -1-1i]);
L = place(A', C', [-5 -6])';
T = feedback(P, reg(P, K, L), +1);
pole(T)
```

## See also

[place](place) · [lqr](lqr) · [kalman](kalman) · [estim](estim) · [feedback](feedback)
