# imcrop

Cut a rectangle out of a picture.

## Syntax

    B = imcrop(A, [x y w h])

## Description

`imcrop` keeps the pixels whose centres are in the rectangle with its corner at column `x` and row `y`. For whole numbers the result has `h+1` rows and `w+1` columns, because both edges are kept.

Choosing the rectangle with the mouse is not supported.

## Example

```matlab
A = magic(6);
B = imcrop(A, [2 1 2 3])
```

## See also

[imread](imread) · [imbinarize](imbinarize)
