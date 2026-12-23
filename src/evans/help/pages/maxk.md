# maxk

The k largest elements.

## Syntax

    B = maxk(A, k)
    B = maxk(A, k, dim)
    [B, I] = maxk(...)

## Description

The largest come first, and NaN last. `I` holds their positions. `mink` finds the smallest the same way.

## Example

```matlab
[B, I] = maxk([5 2 9 1], 2)
```

## See also

[mink](mink) · [max](max) · [sort](sort)
