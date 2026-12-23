# mink

The k smallest elements.

## Syntax

    B = mink(A, k)
    B = mink(A, k, dim)
    [B, I] = mink(...)

## Description

The smallest come first. `I` holds their positions.

## Example

```matlab
B = mink([5 2 9 1], 2)
```

## See also

[maxk](maxk) · [min](min) · [sort](sort)
