# ismatrix

True if an array has two dimensions.

## Syntax

    tf = ismatrix(A)

## Description

`ismatrix(A)` is true when `size(A)` has two entries, that is when `A` is m-by-n for any m and n, empty and scalar included. An array with a third dimension is not a matrix.

## Example

```matlab
ismatrix(ones(2, 3))
ismatrix(ones(2, 2, 2))
```

## See also

[ndims](ndims) · [size](size)
