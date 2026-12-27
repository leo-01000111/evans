# movmin

The smallest value in a moving window.

## Syntax

    y = movmin(x, k)

## Description

`y` has the size of `x`; each element is the smallest of the `k` around it. At the ends the window is cut short. For an even `k` the window has one more element before than after. Matrices go column by column.

## Example

```matlab
movmin([4 2 6 1 7], 3)
```

## See also

[movmax](movmax) · [movmean](movmean) · [movsum](movsum) · [min](min)
