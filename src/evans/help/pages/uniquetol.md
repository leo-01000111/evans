# uniquetol

Different values, up to a tolerance.

## Syntax

    c = uniquetol(x)
    c = uniquetol(x, tol)

## Description

Values closer than `tol` times the largest one count as one. Use it instead of [unique](unique) for results of calculations.

## Example

```matlab
uniquetol([1 1+1e-13 2])
uniquetol([1 1.05 2], 0.1)
```

## See also

[unique](unique) · [ismembertol](ismembertol)
