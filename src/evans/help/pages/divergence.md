# divergence

The divergence of a vector field.

## Syntax

    d = divergence(F, v)

## Description

`divergence(F, v)` is the sum of the derivative of each component of the symbolic field `F` over its own variable in `v`.

## Example

```matlab
syms x y
divergence([x^2 y], [x y])
```

## See also

[curl](curl) · [gradient](gradient) · [laplacian](laplacian)
