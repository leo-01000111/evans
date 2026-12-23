# rref

The reduced row echelon form of a matrix.

## Syntax

    R = rref(A)
    R = rref(A, tol)

## Description

Gauss-Jordan elimination with partial pivoting. Entries below `tol` count as 0.

## Example

```matlab
R = rref([1 2 3; 4 5 6])
```

## See also

[null](null) · [inv](inv)
