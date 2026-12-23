# dare

Solve a discrete algebraic Riccati equation.

## Syntax

    X = dare(A, B, Q, R)
    [X, L, G] = dare(A, B, Q, R, S, E)

## Description

`X` is the stabilising solution, `L` the closed-loop poles and `G` the gain. `idare` returns `[X, K, L]`.

## Example

```matlab
[X, L, G] = dare([1 0.1; 0 1], [0; 0.1], eye(2), 1)
```

## See also

[dlqr](dlqr) · [care](care)
