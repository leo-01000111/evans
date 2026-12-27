# residue

Partial fractions of a ratio of polynomials, and the way back.

## Syntax

    [r, p, k] = residue(b, a)
    [b, a] = residue(r, p, k)

## Description

`residue(b, a)` writes `b(s)/a(s)` as a sum of simple terms: `r(1)/(s - p(1)) + r(2)/(s - p(2)) + ...` plus the polynomial `k`, which is empty when the numerator has a lower degree than the denominator. Each term has a known inverse Laplace transform, `r*exp(p*t)`, so the time response can be read off.

A pole that appears `m` times takes `m` entries in a row, for the powers 1 to `m` of `(s - p)` below the line. Complex poles of real polynomials come in conjugate pairs, with conjugate residues.

`residue(r, p, k)` puts the parts back together. With many repeated poles the split is sensitive to rounding; `partfrac` on a symbolic expression is exact.

## Example

```matlab
% the step response of 2/(s^2 + 3s + 2): divide by s, then split
[r, p, k] = residue(2, [1 3 2 0])
```

The response is `exp(-2t) - 2 exp(-t) + 1`.

## See also

[roots](roots) · [poly](poly) · [conv](conv) · [polyval](polyval) · [ilaplace](ilaplace) · [tf](tf)
