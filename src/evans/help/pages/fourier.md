# fourier

The Fourier transform of a formula.

## Syntax

    F = fourier(f, x, w)

## Description

The integral of `f(x)*exp(-1i*w*x)`. `ifourier` goes back. A transform with no closed form is an error.

## Example

```matlab
syms x
F = fourier(exp(-x^2))
```

## See also

[laplace](laplace)
