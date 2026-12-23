# pagemtimes

The matrix product of each page of two arrays.

## Syntax

    Z = pagemtimes(X, Y)
    Z = pagemtimes(X, transpX, Y, transpY)

## Description

A page is `X(:,:,k)`. `transpX` and `transpY` are `'none'`, `'transpose'` or `'ctranspose'`.

## Example

```matlab
Z = pagemtimes(ones(2, 2, 3), 2*eye(2));
size(Z)
```

## See also

[cat](cat)
