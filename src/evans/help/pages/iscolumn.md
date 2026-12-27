# iscolumn

Whether an array is a column.

## Syntax

    tf = iscolumn(x)

## Description

`iscolumn(x)` is true for an array of size n by 1, with n possibly 0 or 1.

## Example

```matlab
iscolumn([1; 2])
iscolumn([1 2 3])
```

## See also

[isrow](isrow) · [isvector](isvector) · [isscalar](isscalar) · [size](size)
