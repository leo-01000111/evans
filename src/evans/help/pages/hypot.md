# hypot

The length of the hypotenuse, without overflow.

## Syntax

    C = hypot(A, B)

## Description

`hypot(A, B)` is `sqrt(abs(A).^2 + abs(B).^2)`, worked out so that very large and very small values do not overflow or vanish.

## Example

```matlab
hypot(3, 4)
hypot(3e200, 4e200)
```

## See also

[sqrt](sqrt) · [abs](abs) · [norm](norm)
