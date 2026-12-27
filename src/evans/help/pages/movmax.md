# movmax

The largest value in a moving window.

## Syntax

    y = movmax(x, k)

## Description

`y` has the size of `x`; each element is the largest of the `k` around it. At the ends the window is cut short. For an even `k` the window has one more element before than after. Matrices go column by column.

## Example

```matlab
movmax([4 2 6 1 7], 3)
```

## See also

[movmin](movmin) · [movmean](movmean) · [movsum](movsum) · [max](max)
