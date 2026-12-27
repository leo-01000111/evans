# augstate

Add the states to the outputs of a model.

## Syntax

    asys = augstate(sys)

## Description

The outputs of `asys` are those of `sys` followed by its states, so a state feedback can be closed as a gain on the outputs. `sys` must be in state space.

## Example

```matlab
P = ss([0 1; -2 -3], [0; 1], [1 0], 0);
asys = augstate(P);
K = [4 1];
T = feedback(asys, [0 K]);
pole(T)
```

## See also

[ss](ss) · [feedback](feedback) · [lqr](lqr) · [place](place)
