# isAlways

Whether a symbolic condition always holds.

## Syntax

    tf = isAlways(cond)

## Description

`isAlways(cond)` is true when the equation or inequality can be shown to hold for every value of its variables, given what was [assumed](assume). It is false when that cannot be shown.

## Example

```matlab
syms x real
isAlways(x^2 >= 0)
isAlways(sin(x)^2 + cos(x)^2 == 1)
```

## See also

[assume](assume) · [simplify](simplify) · [isequal](isequal)
