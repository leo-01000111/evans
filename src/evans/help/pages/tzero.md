# tzero

The invariant zeros of a model, with several inputs and outputs too.

## Syntax

    z = tzero(sys)
    z = tzero(A, B, C, D)
    [z, nrank] = tzero(sys)

## Description

The invariant zeros are the values of `s` where the matrix `[A - s*I, B; C, D]` loses rank. For a model with one input, one output and no hidden states they are the zeros of its transfer function. For several inputs and outputs they are not the zeros of the separate channels.

A hidden state, one that cannot be controlled or observed, adds its pole to the list. `nrank` is the rank of the transfer matrix at almost every `s`. A model with several inputs and outputs must be in state space.

## Example

```matlab
A = [-1 0; 0 -2]; B = eye(2); C = [1 1; 2 1]; D = eye(2);
z = tzero(A, B, C, D)
```

## See also

[zero](zero) · [pole](pole) · [pzmap](pzmap) · [ctrb](ctrb) · [obsv](obsv)
