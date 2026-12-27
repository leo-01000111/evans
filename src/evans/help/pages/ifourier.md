# ifourier

The inverse Fourier transform.

## Syntax

    f = ifourier(F)
    f = ifourier(F, w, t)

## Description

`ifourier(F, w, t)` turns a function of the frequency `w` into the function of `t` that [fourier](fourier) made it from.

## Example

```matlab
syms w t
ifourier(2*pi*dirac(w - 3), w, t)
```

## See also

[fourier](fourier) · [ilaplace](ilaplace)
