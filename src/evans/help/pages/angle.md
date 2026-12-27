# angle

The phase angle of complex numbers, in radians.

## Syntax

    theta = angle(z)

## Description

`angle(z)` is the angle of each element of `z` in the complex plane, from `-pi` to `pi`. A negative real number has angle `pi`. Use `rad2deg` for degrees, and [unwrap](unwrap) to join jumps of `2*pi` in a phase curve.

## Example

```matlab
angle([1i -1 1+1i])
rad2deg(angle(-1 - 1i))
```

## See also

[abs](abs) · [real](real) · [imag](imag) · [unwrap](unwrap)
