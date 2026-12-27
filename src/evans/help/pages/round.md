# round

Round to the nearest integer, or to a number of decimals.

## Syntax

    Y = round(X)
    Y = round(X, n)

## Description

`round(X)` rounds each element to the nearest integer; a half goes away from zero, so `round(2.5)` is 3 and `round(-2.5)` is -3. `round(X, n)` keeps `n` digits after the decimal point; with a negative `n` it rounds to tens, hundreds and so on.

## Example

```matlab
round([2.5 -2.5 0.4])
round(pi, 3)
round(1234, -2)
```

## See also

[floor](floor) · [fix](fix) · [ceil](ceil) · [mod](mod)
