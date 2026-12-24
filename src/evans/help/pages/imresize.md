# imresize

Make a picture larger or smaller.

## Syntax

    B = imresize(A, scale)
    B = imresize(A, [rows cols])
    B = imresize(A, ..., method)

## Description

`imresize` interpolates each colour of the picture. The method is `'bicubic'`, `'bilinear'` or `'nearest'`; the first is used when none is given. When the picture shrinks, pixels are averaged over a wider area, which avoids false patterns.

One of `rows` and `cols` can be `NaN`: it then keeps the proportions.

## Example

```matlab
A = magic(4);
B = imresize(A, 2);
size(B)
```

## See also

[imcrop](imcrop) · [imread](imread)
