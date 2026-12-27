# append

Several models as one, with nothing between them.

## Syntax

    sys = append(sys1, sys2, ...)

## Description

The inputs of the result are those of `sys1`, then those of `sys2` and so on, and the same for the outputs. A number stands for a gain. The result is in state space if one of the models is, and a transfer function otherwise.

To put models that share inputs or outputs together, write them as a matrix: `[G1 G2]` adds the outputs of two models, `[G1; G2]` feeds both the same input, and `[G11 G12; G21 G22]` is a model with two inputs and two outputs.

## Example

```matlab
sys = append(tf(1, [1 1]), 5);
size(sys)
dcgain(sys)
```

## See also

[connect](connect) · [series](series) · [parallel](parallel) · [ss](ss)
