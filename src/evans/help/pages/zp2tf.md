# zp2tf

Numerator and denominator from zeros, poles and gain.

## Syntax

    [b, a] = zp2tf(z, p, k)

## Description

`z` and `p` are columns of zeros and poles. `b` is filled with zeros in front to the length of `a`.

## Example

```matlab
[b, a] = zp2tf(-2, [-1; -3], 4)
```

## See also

[tf2zp](tf2zp) · [zpk](zpk) · [tf](tf) · [poly](poly)
