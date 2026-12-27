# icare

Solve the continuous Riccati equation.

## Syntax

    [X, K, L] = icare(A, B, Q, R, S, E, G)

## Description

`X` is the solution that makes the loop stable, `K` the gain and `L` the poles of the loop. Leave out what you do not need: `icare(A, B, Q, R)`. [lqr](lqr) gives the gain straight away.

## Example

```matlab
[X, K, L] = icare([0 1; 0 0], [0; 1], eye(2), 1)
```

## See also

[idare](idare) · [care](care) · [lqr](lqr)
