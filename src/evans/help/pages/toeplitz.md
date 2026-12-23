# toeplitz

A matrix that is constant along its diagonals.

## Syntax

    T = toeplitz(r)
    T = toeplitz(c, r)

## Description

`toeplitz(r)` is symmetric with `r` as its first row. `toeplitz(c, r)` has `c` as its first column and `r` as its first row.

## Example

```matlab
T = toeplitz([1 2 3], [1 5 6])
```

## See also

[hankel](hankel) · [magic](magic)
