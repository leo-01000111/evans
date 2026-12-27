# vander

Vandermonde matrix.

## Syntax

    A = vander(v)

## Description

The columns of `A` are powers of `v`, with the last one all ones: solving `vander(x)\y` finds the polynomial through the points `(x, y)`.

## Example

```matlab
x = [1; 2; 3];  y = [2; 5; 10];
p = vander(x) \ y
```

The polynomial through the three points is `x^2 + 1`.

## See also

[polyfit](polyfit) · [compan](compan)
