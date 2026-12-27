# mod

Remainder after division, with the sign of the divisor.

## Syntax

    M = mod(A, B)

## Description

`mod(A, B)` is `A - floor(A/B)*B`, element by element. For a positive `B` the result lies from 0 up to `B`, also for a negative `A`: `mod(-1, 3)` is 2. `mod(A, 0)` is `A`. Use it to wrap an angle: `mod(a, 2*pi)`.

## Example

```matlab
mod([5 -1 6], 3)
wrapped = mod(-pi/2, 2*pi)
```

## See also

[rem](rem) · [floor](floor) · [idivide](idivide)
