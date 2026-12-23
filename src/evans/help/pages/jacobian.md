# jacobian

The matrix of partial derivatives.

## Syntax

    J = jacobian(f, v)

## Description

One row for each element of `f` and one column for each variable of `v`.

## Example

```matlab
syms x y
J = jacobian([x*y; x + y^2], [x y])
```

## See also

[gradient](gradient) · [hessian](hessian)
