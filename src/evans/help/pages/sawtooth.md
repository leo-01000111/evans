# sawtooth

A sawtooth or triangle wave.

## Syntax

    y = sawtooth(t)
    y = sawtooth(t, w)

## Description

`sawtooth(t)` rises from -1 to 1 over each period of `2*pi`. `w` is the share of the period spent rising: 1 by default, 0.5 for a triangle.

## Example

```matlab
t = 0:0.01:4*pi;
plot(t, sawtooth(t, 0.5))
```

## See also

[square](square) · [sin](sin)
