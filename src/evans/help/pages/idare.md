# idare

Solve the discrete Riccati equation.

## Syntax

    [X, K, L] = idare(A, B, Q, R, S, E)

## Description

`X` is the solution that makes the loop stable, `K` the gain and `L` the poles of the loop. [dlqr](dlqr) gives the gain straight away.

## Example

```matlab
[X, K, L] = idare(0.5, 1, 1, 1)
```

## See also

[icare](icare) · [dare](dare) · [dlqr](dlqr)
