# movstd

The standard deviation in a moving window.

## Syntax

    S = movstd(A, k)
    S = movstd(A, [kb kf])

## Description

The window has `k` elements, or `kb` back and `kf` forward, and is cut at the ends. `movvar`, `movsum`, `movmax`, `movmin` and `movprod` work the same way.

## Example

```matlab
S = movstd([1 2 4 8], 3)
```

## See also

[movmean](movmean) · [var](var)
