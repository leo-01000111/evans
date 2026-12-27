# collect

Gather the powers of a variable.

## Syntax

    g = collect(f)
    g = collect(f, x)

## Description

`collect(f, x)` writes `f` as a polynomial in `x`, with what goes with each power gathered into one coefficient.

## Example

```matlab
syms s K
collect(s*(s + 2) + K*s + K, s)
```

## See also

[expand](expand) · [factor](factor) · [simplify](simplify) · [coeffs](coeffs)
