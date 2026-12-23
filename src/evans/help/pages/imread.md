# imread

Read a picture from a file.

## Syntax

    A = imread(filename)

## Description

A grey picture is a matrix, a colour one has three pages for red, green and blue. PNG, JPEG, BMP, GIF and TIFF files are read.

## Example

```matlab
A = uint8(magic(8));
imwrite(A, 'm.png')
B = imread('m.png');
isequal(A, B)
```

## See also

[imwrite](imwrite) · [imshow](imshow)
