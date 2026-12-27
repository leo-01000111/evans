# fftshift

Put frequency zero in the middle of a spectrum.

## Syntax

    Y = fftshift(X)
    Y = fftshift(X, dim)

## Description

[fft](fft) starts at frequency zero, with the negative frequencies in the second half. `fftshift` swaps the halves, so the axis runs from negative to positive. [ifftshift](ifftshift) undoes it; for an odd length the two differ.

## Example

```matlab
fftshift(1:5)
N = 8;
f = (-N/2:N/2-1)/N;
Y = fftshift(fft(cos(2*pi*(0:N-1)/4)));
```

## See also

[ifftshift](ifftshift) · [fft](fft)
