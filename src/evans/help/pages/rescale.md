# rescale

Scale the data to a given range.

## Syntax

    B = rescale(A)
    B = rescale(A, l, u)

## Description

`rescale(A)` maps the smallest element of `A` to 0 and the largest to 1, linearly, over the whole array. `rescale(A, l, u)` maps them to `l` and `u`. If every element is equal, the result is `l`. `NaN` stays `NaN`.

## Example

```matlab
rescale([1 2 3], -1, 1)
```

## See also

[normalize](normalize) · [min](min) · [max](max)
