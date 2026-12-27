# realsqrt

A square root that refuses negative numbers.

## Syntax

    y = realsqrt(x)

## Description

`realsqrt(x)` is `sqrt(x)`, except that it stops with an error when an element is negative instead of giving a complex number.

## Example

```matlab
realsqrt([4 9 16])
```

## See also

[sqrt](sqrt) · [reallog](reallog) · [realpow](realpow)
