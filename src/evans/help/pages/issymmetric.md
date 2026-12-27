# issymmetric

Whether a matrix equals its transpose.

## Syntax

    tf = issymmetric(A)
    tf = issymmetric(A, 'skew')

## Description

The test is exact: a difference of one rounding error is enough for 0.
With `'skew'` the question is whether `A` equals `-A.'`.

## Example

```matlab
tf = issymmetric([1 2; 2 1])
```

## See also

[chol](chol)
