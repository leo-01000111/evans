# nextpow2

The exponent of the next power of two.

## Syntax

    p = nextpow2(n)

## Description

`nextpow2(n)` is the smallest whole `p` with `2^p >= abs(n)`, for each element. It is used to pick a length for [fft](fft).

## Example

```matlab
n = 1000;
N = 2^nextpow2(n)
```

## See also

[pow2](pow2) · [log2](log2) · [fft](fft)
