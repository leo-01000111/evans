# rcond

How close a matrix is to singular, from 1 to 0.

## Syntax

    r = rcond(A)

## Description

`rcond(A)` is an estimate of the reciprocal of the condition number of a square matrix, in the 1-norm. Near 1 the matrix is well conditioned; near `eps` it is as good as singular, and `A\b` has no digits left.

## Example

```matlab
rcond([1 2; 3 4])
rcond([1 2; 2 4])
```

## See also

[cond](cond) · [inv](inv) · [det](det)
