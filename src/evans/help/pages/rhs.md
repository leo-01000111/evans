# rhs

The right side of a symbolic equation.

## Syntax

    r = rhs(eq)

## Description

`rhs(eq)` is what stands after `==`, `<` or `>`. [lhs](lhs) is the other side.

## Example

```matlab
syms x
eq = x^2 == 4;
rhs(eq)
```

## See also

[lhs](lhs) · [solve](solve)
