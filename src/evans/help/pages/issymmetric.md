# issymmetric

Whether a matrix equals its transpose.

## Syntax

    tf = issymmetric(A)

## Description

The test is exact: a difference of one rounding error is enough for 0.

## Example

```matlab
tf = issymmetric([1 2; 2 1])
```

## See also

[chol](chol)
