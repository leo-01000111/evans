# isinf

Which elements are infinite.

## Syntax

    B = isinf(A)

## Description

True for `Inf` and `-Inf`. [isfinite](isfinite) is true for everything that is neither infinite nor `NaN`.

## Example

```matlab
isinf([1 Inf -Inf NaN])
```

## See also

[isfinite](isfinite) · [isnan](isnan)
