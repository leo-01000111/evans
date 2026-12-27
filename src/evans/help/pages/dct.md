# dct

The discrete cosine transform.

## Syntax

    y = dct(x)

## Description

`dct(x)` writes a signal as a sum of cosines, with real coefficients scaled so that `norm(y)` is `norm(x)`. Smooth signals need few of them. [idct](idct) goes back.

## Example

```matlab
y = dct([1 2 3 4])
idct(y)
```

## See also

[idct](idct) · [fft](fft)
