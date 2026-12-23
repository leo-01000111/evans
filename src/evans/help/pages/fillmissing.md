# fillmissing

Replace missing elements.

## Syntax

    B = fillmissing(A, 'constant', v)
    B = fillmissing(A, method)

## Description

`method` is `'previous'`, `'next'`, `'nearest'` or `'linear'`.

## Example

```matlab
B = fillmissing([1 NaN 3], 'linear')
```

## See also

[ismissing](ismissing) · [rmmissing](rmmissing)
