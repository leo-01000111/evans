# realpow

A power that refuses complex results.

## Syntax

    z = realpow(x, y)

## Description

`realpow(x, y)` is `x.^y`, except that it stops with an error when a result would be complex, as for a negative number to a fraction.

## Example

```matlab
realpow([1 2 3], 2)
```

## See also

[realsqrt](realsqrt) · [reallog](reallog)
