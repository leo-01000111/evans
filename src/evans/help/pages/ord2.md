# ord2

A second-order model from its natural frequency and damping.

## Syntax

    [num, den] = ord2(wn, z)
    [A, B, C, D] = ord2(wn, z)

## Description

The model is `1/(s^2 + 2*z*wn*s + wn^2)`: polynomials with two outputs, state-space matrices with four. Its gain at zero frequency is `1/wn^2`, not 1; multiply the numerator by `wn^2` for a unit gain.

## Example

```matlab
wn = 3; z = 0.4;
[num, den] = ord2(wn, z);
G = tf(wn^2*num, den);
step(G)
```

## See also

[tf](tf) · [ss](ss) · [damp](damp) · [stepinfo](stepinfo)
