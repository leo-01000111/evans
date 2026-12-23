# gradient

Differences between neighbouring samples, or the symbolic gradient.

## Syntax

    FX = gradient(F)
    [FX, FY] = gradient(F, hx, hy)
    g = gradient(f, vars)

## Description

For samples, `gradient` takes central differences and one-sided ones at the ends. `FX` runs along the columns (x) and `FY` along the rows (y). A spacing is a number or a vector of coordinates.

For a symbolic `f` the result is the column of its partial derivatives.

## Example

```matlab
x = 0:0.1:1;
dy = gradient(x.^2, 0.1)
```

## See also

[diff](diff) · [del2](del2) · [jacobian](jacobian)
