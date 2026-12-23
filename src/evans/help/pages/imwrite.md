# imwrite

Write a picture to a file.

## Syntax

    imwrite(A, filename)

## Description

`A` holds `uint8` values, or numbers from 0 to 1. The ending of the name sets the format.

## Example

```matlab
imwrite(rand(16), 'noise.png')
```

## See also

[imread](imread)
