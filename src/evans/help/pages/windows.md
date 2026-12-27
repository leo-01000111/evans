# windows

Windows that fade a signal at both ends before a spectrum.

## Syntax

    w = bartlett(n)
    w = barthannwin(n)
    w = blackmanharris(n)
    w = bohmanwin(n)
    w = chebwin(n, r)
    w = flattopwin(n)
    w = gausswin(n, alpha)
    w = nuttallwin(n)
    w = parzenwin(n)
    w = triang(n)
    w = tukeywin(n, r)

## Description

Each gives a column of `n` weights to multiply a signal with. A spectrum of a piece cut out of a signal leaks into its neighbours; a window trades that leakage for a wider peak.

`chebwin` keeps every side lobe `r` dB down (100). `gausswin` gets narrower with `alpha` (2.5). `tukeywin` is flat with a cosine at both ends that takes the share `r` of the length (0.5). `flattopwin` reads the height of a peak best, and has the widest one.

[hann](hann), [hamming](hamming), [blackman](blackman) and [kaiser](kaiser) have pages of their own.

## Example

```matlab
w = tukeywin(9, 0.5)'
x = sin(0.3*(0:63));
X = abs(fft(x .* gausswin(64)'));
```

## See also

[hann](hann) · [hamming](hamming) · [blackman](blackman) · [kaiser](kaiser) · [fft](fft)
