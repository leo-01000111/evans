# flip

Reverse the order of the elements.

## Syntax

    B = flip(A)
    B = flip(A, dim)

## Description

A vector is reversed; a matrix is turned upside down. `flip(A, 2)` mirrors it left to right.

## Example

```matlab
flip([1 2 3])
flip([1 2; 3 4], 2)
```

## See also

[fliplr](fliplr) · [flipud](flipud) · [rot90](rot90)
