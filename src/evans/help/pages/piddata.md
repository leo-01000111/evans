# piddata

The gains of a PID controller.

## Syntax

    [Kp, Ki, Kd, Tf, Ts] = piddata(C)

## Description

`Kp`, `Ki` and `Kd` are the proportional, integral and derivative gains, `Tf` the time constant of the derivative filter and `Ts` the sample time, 0 for a continuous controller.

`C` can be a [pid](pid) or a continuous transfer function of that form, such as one computed by hand: the gains are worked out from its coefficients. Anything else is an error.

## Example

```matlab
C = tf([3 2 1], [1 0])
[Kp, Ki, Kd] = piddata(C)
```

## See also

[pid](pid) · [pidtune](pidtune) · [tfdata](tfdata)
