# repmat

Tile an array: repeat it a number of times down and across.

## Syntax

    B = repmat(A, n)
    B = repmat(A, m, n)
    B = repmat(A, [m n])

## Description

`repmat(A, m, n)` stacks `m` copies of `A` vertically and `n` copies horizontally, so a p-by-q array becomes (p*m)-by-(q*n). `repmat(A, [m n])` is the same. `repmat(A, n)` repeats `n` times in both directions.

With a scalar `A`, `repmat(7, 3)` is a 3-by-3 matrix of sevens, the same as `7*ones(3)`.

Text is repeated like a matrix of characters: `repmat('ab', 1, 3)` is `'ababab'`, and `repmat('ab', 2, 1)` is a 2-by-2 char array with two rows `'ab'`.

`repmat(A, m, n, p)` and `repmat(A, [m n p])` tile into a third dimension as well.

A cell array, string array or struct array is tiled the same way and stays one: `repmat({1, 'a'}, 2, 2)` is a 2-by-4 cell array. An empty one keeps its size, so `repmat(cell(2, 0), 2, 3)` is 4-by-0. A cell or struct array tiles into a third dimension too: `repmat({1, 2}, 1, 1, 2)` is a 1-by-2-by-2 cell array, and an N-D one is tiled the same way.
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
