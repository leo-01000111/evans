# rot90

Turn an array by 90 degrees.

## Syntax

    B = rot90(A)
    B = rot90(A, k)

## Description

`rot90(A)` turns `A` a quarter turn counter-clockwise: the last column becomes the first row. `rot90(A, k)` turns it `k` quarter turns, clockwise when `k` is negative. Evans turns numeric and logical arrays.

## Example

```matlab
rot90(magic(3))
rot90([1 2 3], -1)
```

## See also

[circshift](circshift) · [reshape](reshape) · [permute](permute)
