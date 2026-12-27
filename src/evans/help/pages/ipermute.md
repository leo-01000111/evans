# ipermute

Undo permute.

## Syntax

    A = ipermute(B, order)

## Description

`ipermute(permute(A, order), order)` is `A`.

## Example

```matlab
B = permute(ones(2, 3, 4), [3 1 2]);
size(ipermute(B, [3 1 2]))
```

## See also

[permute](permute) · [shiftdim](shiftdim)
