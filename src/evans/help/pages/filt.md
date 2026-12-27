# filt

A sampled transfer function written in powers of z^-1.

## Syntax

    H = filt(num, den)
    H = filt(num, den, Ts)

## Description

Digital filters are usually written `(b0 + b1 z^-1 + ...)/(1 + a1 z^-1 + ...)`. `filt` takes those coefficients in that order, whatever the lengths of the two vectors, where `tf(num, den, Ts)` reads them as descending powers of `z`. The two differ as soon as the lengths differ.

The result is a normal sampled model and prints in powers of `z`. Without `Ts` the sample time is unspecified.

## Example

```matlab
% y(k) = 0.5 y(k-1) + u(k) + 0.2 u(k-1)
H = filt([1 0.2], [1 -0.5], 0.1)
step(H)
```

## See also

[tf](tf) · [filter](filter) · [c2d](c2d) · [freqz](freqz)
