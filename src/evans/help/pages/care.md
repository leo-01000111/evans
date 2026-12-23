# care

Solve a continuous algebraic Riccati equation.

## Syntax

    X = care(A, B, Q, R)
    [X, L, G] = care(A, B, Q, R, S, E)

## Description

`X` is the stabilising solution, `L` the closed-loop poles and `G` the gain. `icare` returns the gain before the poles, as `[X, K, L]`. `dare` and `idare` solve the discrete equation.

## Example

```matlab
[X, L, G] = care([0 1; 0 0], [0; 1], eye(2), 1)
```

## See also

[lqr](lqr) · [dare](dare)
