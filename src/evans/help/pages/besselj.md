# besselj

Bessel functions of the first kind.

## Syntax

    J = besselj(nu, z)
    J = besselj(nu, z, 1)

## Description

`nu` is the order. With a third argument 1 the result is scaled by `exp(-abs(imag(z)))`. `bessely`, `besseli` and `besselk` are the other kinds.

## Example

```matlab
J = besselj(0, 0:3)
```

## See also

[gammainc](gammainc)
