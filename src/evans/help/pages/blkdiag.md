# blkdiag

A matrix with the given blocks on its diagonal.

## Syntax

    B = blkdiag(A1, A2, ...)

## Description

The blocks may have any sizes; everything outside them is 0.

## Example

```matlab
B = blkdiag([1 2; 3 4], 5)
```

## See also

[cat](cat) · [eye](eye)
