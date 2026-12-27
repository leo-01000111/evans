# cconv

Circular convolution.

## Syntax

    c = cconv(a, b, n)

## Description

`cconv(a, b, n)` is the convolution with what goes past length `n` wrapped round to the start, the same as `ifft(fft(a, n).*fft(b, n))`.

## Example

```matlab
cconv([1 2 3], [1 1], 3)
```

## See also

[conv](conv) · [fft](fft)
