# bitset

Change a bit of a whole number.

## Syntax

    b = bitset(a, k)
    b = bitset(a, k, v)

## Description

Bit `k`, counted from 1 at the low end, becomes `v`: 1 by default, or 0.

## Example

```matlab
bitset(5, 2)
bitset(uint8(5), 1, 0)
```

## See also

[bitget](bitget) · [bitor](bitor) · [dec2bin](dec2bin)
