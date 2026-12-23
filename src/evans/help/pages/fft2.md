# fft2

The two-dimensional discrete Fourier transform.

## Syntax

    Y = fft2(X)
    Y = fft2(X, m, n)

## Description

`fft2` transforms the columns and then the rows. With `m` and `n`, `X` is cut or padded with zeros first. `ifft2` goes back.

## Example

```matlab
Y = fft2(magic(3));
X = ifft2(Y)
```

## See also

[ifft2](ifft2) · [conv2](conv2)
