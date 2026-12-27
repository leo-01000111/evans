# laplacian

The Laplacian of a symbolic function.

## Syntax

    l = laplacian(f, v)

## Description

`laplacian(f, v)` is the sum of the second derivatives of `f` over the variables in `v`.

## Example

```matlab
syms x y
laplacian(x^2 + y^2, [x y])
```

## See also

[gradient](gradient) · [divergence](divergence) · [curl](curl) · [hessian](hessian)
