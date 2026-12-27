# ss2ss

Change the states of a state-space model.

## Syntax

    sys2 = ss2ss(sys, T)

## Description

The same system written in the states `z = T*x`: its matrices are `T*A/T`, `T*B`, `C/T` and `D`. The input-output behaviour does not change.

## Example

```matlab
sys = ss([0 1; -2 -3], [0; 1], [1 0], 0);
sys2 = ss2ss(sys, [1 1; 0 1]);
pole(sys2)
```

## See also

[canon](canon) · [balreal](balreal) · [ss](ss)
