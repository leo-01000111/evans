# deconv

Divide one polynomial by another.

## Syntax

    q = deconv(b, a)
    [q, r] = deconv(b, a)

## Description

`q` is the quotient of the polynomials with the coefficients `b` and `a`, highest power first, and `r` the remainder, so that `b` equals `conv(a, q) + r`. For signals it undoes [conv](conv). The first element of `a` must not be zero.

## Example

```matlab
[q, r] = deconv([1 5 6], [1 2])
```

`s^2 + 5s + 6` divided by `s + 2` is `s + 3`, with nothing left over.

## See also

[conv](conv) · [roots](roots) · [poly](poly) · [polyval](polyval)
