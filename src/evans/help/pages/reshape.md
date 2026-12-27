# reshape

Rearrange the elements of an array into a new number of rows and columns.

## Syntax

    B = reshape(A, m, n)
    B = reshape(A, [m n])

## Description

`reshape(A, m, n)` returns an m-by-n array holding the elements of `A` in the same column-major order: down the first column, then down the second, and so on. `reshape(A, [m n])` does the same with the sizes in one vector. The total number of elements must stay the same, so `m*n` must equal `numel(A)`.

One of the sizes can be `[]`, which is then worked out: `reshape(x, [], 2)` has two columns. To turn any array into a column, `A(:)` needs no sizes.

The number of elements must not change: `reshape(1:6, 4, 2)` is an error.

`reshape(A, 2, 3, 4)` makes an N-D array, and one size may be `[]`, which Evans works out: `reshape(A, [], 4)`. Elements are taken column by column, so the number of elements must not change.
## Example

```matlab
y = 1:6;
Y = reshape(y, 2, 3)
```

```matlab
K = reshape([2 0.5 1 3], 2, 2)
```

## See also

[size](size) · [numel](numel) · [repmat](repmat) · [zeros](zeros)
