# hankel

A matrix that is constant along its anti-diagonals.

## Syntax

    H = hankel(c)
    H = hankel(c, r)

## Description

`c` is the first column and `r` the last row; without `r` the rest is 0.

## Example

```matlab
H = hankel([1 2 3])
```

## See also

[toeplitz](toeplitz)
