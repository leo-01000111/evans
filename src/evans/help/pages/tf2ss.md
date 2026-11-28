# tf2ss

State-space realisation of a transfer function.

## Syntax

    sys = tf2ss(G)
    [A, B, C, D] = tf2ss(num, den)

## Description

`sys = tf2ss(G)` returns a state-space model with the same input-output behaviour as the transfer function `G`. The realisation is the controller canonical form: for `G = (b1 s + b2)/(s^2 + a1 s + a2)` it has `A = [-a1 -a2; 1 0]`, `B = [1; 0]` and `C = [b1 b2]`, the same matrices MATLAB's `tf2ss` returns.

`[A, B, C, D] = tf2ss(num, den)` works on the coefficient vectors, as in MATLAB, and gives the same canonical form; a numerator with several rows gives one row of `C` and `D` per row. `ss(G)` gives the same model.

A transfer function has many realisations. This one is controllable by construction; [canon](canon) gives the modal and observable forms.

## Example

```matlab
G = tf([1 3], [1 3 2]);
sys = tf2ss(G);
[A, B, C, D] = ssdata(sys)
```

## See also

[ss2tf](ss2tf) · [ss](ss) · [ssdata](ssdata) · [canon](canon) · [tf](tf)
