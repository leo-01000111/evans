# equationsToMatrix

Linear equations as a matrix and a right-hand side.

## Syntax

    [A, b] = equationsToMatrix(eqns, vars)

## Description

`A\b` solves them.

## Example

```matlab
syms x y
[A, b] = equationsToMatrix([x + y == 3, x - y == 1], [x y])
```

## See also

[solve](solve)
