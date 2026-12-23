# del2

The discrete Laplacian of samples.

## Syntax

    L = del2(U)
    L = del2(U, h)

## Description

`L` is a quarter of the Laplacian of a matrix `U`, as in MATLAB, so `4*del2(U, h)` approximates it.

## Example

```matlab
[X, Y] = meshgrid(0:4);
L = 4*del2(X.^2 + Y.^2)
```

## See also

[gradient](gradient) · [diff](diff)
