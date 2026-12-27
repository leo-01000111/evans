# isfinite

Which elements are ordinary numbers.

## Syntax

    B = isfinite(A)

## Description

False for `Inf`, `-Inf` and `NaN`, true for the rest.

## Example

```matlab
isfinite([1 Inf NaN])
```

## See also

[isinf](isinf) · [isnan](isnan)
