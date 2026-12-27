# shiftdim

Move the sides of an array round.

## Syntax

    B = shiftdim(A)
    B = shiftdim(A, n)

## Description

`shiftdim(A)` drops the sides of length 1 in front. `shiftdim(A, n)` moves the first `n` sides to the end, or puts sides of length 1 in front for a negative `n`.

## Example

```matlab
size(shiftdim(ones(1, 1, 3)))
```

## See also

[permute](permute) · [squeeze](squeeze) · [reshape](reshape)
