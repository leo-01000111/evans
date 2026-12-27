# isdiag

Whether a matrix is diagonal.

## Syntax

    tf = isdiag(A)

## Description

`isdiag(A)` is true when every element off the diagonal is zero.

## Example

```matlab
isdiag(eye(3))
isdiag([1 2; 0 3])
```

## See also

[istril](istril) · [istriu](istriu) · [diag](diag)
