# repmat

Tile an array: repeat it a number of times down and across.

## Syntax

    B = repmat(A, n)
    B = repmat(A, m, n)
    B = repmat(A, [m n])

## Description

`repmat(A, m, n)` stacks `m` copies of `A` vertically and `n` copies horizontally, so a p-by-q array becomes (p*m)-by-(q*n). `repmat(A, [m n])` is the same. `repmat(A, n)` repeats `n` times in both directions.

With a scalar `A`, `repmat(7, 3)` is a 3-by-3 matrix of sevens, the same as `7*ones(3)`.

Text is repeated across only: `repmat('ab', 1, 3)` is `'ababab'`. Evans has no text with several rows, so `repmat('ab', 2, 1)` stops with an error; use a cell array for a list of texts.

`repmat(A, m, n, p)` and `repmat(A, [m n p])` tile into a third dimension as well.

A cell array, string array or struct array is tiled the same way and stays one: `repmat({1, 'a'}, 2, 2)` is a 2-by-4 cell array. An empty one keeps its size, so `repmat(cell(2, 0), 2, 3)` is 4-by-0. Tiling a cell or struct array into a third dimension is not supported.
## Example

```matlab
row = [1 0 -1];
M = repmat(row, 3, 1)
```

```matlab
pulse = [ones(1, 5), zeros(1, 5)];
u = repmat(pulse, 1, 3);
fprintf('%d samples\n', numel(u))
```

## See also

[ones](ones) · [zeros](zeros) · [reshape](reshape) · [size](size)
