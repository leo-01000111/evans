# lhs

The left side of a symbolic equation.

## Syntax

    l = lhs(eq)

## Description

`lhs(eq)` is what stands before `==`, `<` or `>`. [rhs](rhs) is the other side.

## Example

```matlab
syms x
eq = x^2 == 4;
lhs(eq) - rhs(eq)
```

## See also

[rhs](rhs) · [solve](solve)
