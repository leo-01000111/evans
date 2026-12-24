# imbinarize

Turn a grey picture into black and white.

## Syntax

    BW = imbinarize(A)
    BW = imbinarize(A, level)

## Description

`imbinarize` is true where the picture is brighter than `level`, a number from 0 (black) to 1 (white). Without a level it uses [graythresh](graythresh).

The `'adaptive'` method is not supported.

## Example

```matlab
A = [0.1 0.2; 0.8 0.9];
BW = imbinarize(A)
```

## See also

[graythresh](graythresh) · [imcrop](imcrop)
