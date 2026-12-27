# series

Series (cascade) connection of systems: the output of each one drives the next.

## Syntax

    sys = series(sys1, sys2)
    sys = series(sys1, sys2, sys3, ...)

## Description

`sys = series(sys1, sys2)` returns `sys2*sys1`, the system whose input goes into `sys1` and whose output comes out of `sys2`. For single-input single-output models the order does not matter and the result equals `sys1*sys2`.

`series(sys1, sys2, sys3, ...)` chains any number of systems in the order given.

The systems can be transfer functions or state-space models, and a plain number acts as a gain. A mix of a state-space model and a transfer function can give either kind; `ss` or `tf` of the result chooses. MATLAB's form with index vectors, `series(sys1, sys2, outputs1, inputs2)`, stops with an error; index the models instead, `sys2(:, inputs2) * sys1(outputs1, :)`.

Writing the product directly, `C*G`, gives the same result and is more common in scripts.

## Example

```matlab
G1 = tf(1, [1 1]);
G2 = tf(2, [1 3]);
G = series(G1, G2)
step(G)
```

## See also

[parallel](parallel) · [feedback](feedback) · [tf](tf) · [minreal](minreal)
