# issorted

Whether an array is sorted.

## Syntax

    tf = issorted(A)
    tf = issorted(A, dim, 'descend')

## Description

A matrix is checked along each column, or along dimension `dim`.

## Example

```matlab
tf = issorted([1 2 2 5])
```

## See also

[sort](sort)
