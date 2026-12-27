# eps

The gap between a number and the next larger one.

## Syntax

    e = eps
    e = eps(x)

## Description

`eps` is `2^-52`, about `2.2e-16`: the relative accuracy of a double. `eps(x)` is the gap at `x`. Because of it, compare results of calculations with a tolerance: `abs(a - b) < 1e-9`, not `a == b`.

## Example

```matlab
0.1 + 0.2 == 0.3
abs(0.1 + 0.2 - 0.3) < 10*eps
```

## See also

[flintmax](flintmax) · [double](double) · [round](round)
