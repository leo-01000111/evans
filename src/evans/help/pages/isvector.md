# isvector

Whether an array is a row or a column.

## Syntax

    tf = isvector(x)

## Description

`isvector(x)` is true for an array of size 1 by n or n by 1. A single number counts, `[]` does not.

## Example

```matlab
isvector([1 2 3])
isvector(eye(2))
```

## See also

[isrow](isrow) · [iscolumn](iscolumn) · [isscalar](isscalar) · [ismatrix](ismatrix)
