# rank

Number of independent rows or columns.

## Syntax

    k = rank(A)

## Description

`rank(A)` counts the singular values of `A` that are not zero within rounding. In control it tells whether a system is controllable: `rank(ctrb(sys))` must equal the number of states.

## Example

```matlab
A = [0 1; -2 -3];  B = [0; 1];
rank(ctrb(A, B))
```

The rank is 2, the number of states, so the pair is controllable.

## See also

[ctrb](ctrb) · [obsv](obsv) · [svd](svd) · [det](det)
