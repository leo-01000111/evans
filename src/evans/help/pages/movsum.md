# movsum

The sum over a moving window.

## Syntax

    y = movsum(x, k)

## Description

`y` has the size of `x`; each element is the sum of the `k` around it. At the ends the window is cut short. For an even `k` the window has one more element before than after. Matrices go column by column. `movprod` and `movvar` give the product and the variance in the same way.

## Example

```matlab
movsum(1:5, 3)
```

## See also

[movmean](movmean) · [movmin](movmin) · [movmax](movmax) · [sum](sum)
