# vpa

A value with as many digits as you ask for.

## Syntax

    y = vpa(x)
    y = vpa(x, d)

## Description

`vpa(x, d)` works out `x` to `d` significant digits, 32 by default. Give it an exact symbolic value: `vpa(exp(sym(1)), 40)`. In `vpa(exp(1), 40)` the number has already been rounded to about 16 digits, so only those are right.

## Example

```matlab
vpa(sym(pi), 40)
vpa(sym(1)/3)
```

## See also

[sym](sym) · [double](double) · [vpasolve](vpasolve)
