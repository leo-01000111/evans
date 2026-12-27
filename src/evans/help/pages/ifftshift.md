# ifftshift

Undo fftshift.

## Syntax

    X = ifftshift(Y)
    X = ifftshift(Y, dim)

## Description

`ifftshift` puts frequency zero back at the start, ready for [ifft](ifft). For an even length it does the same as [fftshift](fftshift).

## Example

```matlab
ifftshift(fftshift(1:5))
```

## See also

[fftshift](fftshift) · [ifft](ifft)
