# square

A square wave.

## Syntax

    x = square(t)
    x = square(t, duty)

## Description

The period is 2*pi, and `duty` is the percentage of it at 1. `sawtooth(t, width)` makes the triangle and sawtooth.

## Example

```matlab
t = 0:0.5:6;
x = square(t)
```

## See also

[chirp](chirp)
