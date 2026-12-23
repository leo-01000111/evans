# hessian

The matrix of second derivatives.

## Syntax

    H = hessian(f, v)

## Description

`laplacian`, `divergence` and `curl` are there too.

## Example

```matlab
syms x y
H = hessian(x^2*y, [x y])
```

## See also

[jacobian](jacobian)
