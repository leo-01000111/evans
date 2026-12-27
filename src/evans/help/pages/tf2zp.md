# tf2zp

Zeros, poles and gain from numerator and denominator.

## Syntax

    [z, p, k] = tf2zp(b, a)

## Description

`b` and `a` hold the coefficients, highest power first; `z` and `p` are columns. [zpkdata](zpkdata) does it for a model.

## Example

```matlab
[z, p, k] = tf2zp([1 2], [1 3 2])
```

## See also

[zp2tf](zp2tf) · [zpk](zpk) · [zpkdata](zpkdata) · [roots](roots)
