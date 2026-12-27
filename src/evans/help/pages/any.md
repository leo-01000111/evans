# any

Whether any element is true.

## Syntax

    B = any(A)
    B = any(A, dim)

## Description

For a vector, `any(A)` is true when at least one element is not zero. For a matrix there is one answer per column, and `any(A, 2)` gives one per row. To ask about a whole matrix, write `any(A(:))`.

## Example

```matlab
any([0 0 3])
any(real(roots([1 -1 2])) > 0)
```

The second line asks whether a polynomial has a root in the right half-plane.

## See also

[all](all) · [find](find)
