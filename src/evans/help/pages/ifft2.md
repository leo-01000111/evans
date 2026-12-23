# ifft2

The inverse of fft2.

## Syntax

    X = ifft2(Y)
    X = ifft2(Y, m, n)

## Description

The result is real when its imaginary part is only round-off.

## Example

```matlab
X = ifft2(fft2([1 2; 3 4]))
```

## See also

[fft2](fft2)
