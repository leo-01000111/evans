# cat

Join arrays along any dimension.

## Syntax

    C = cat(dim, A, B, ...)

## Description

`cat(1, A, B)` stacks vertically, the same as `[A; B]`. `cat(2, A, B)` joins side by side, the same as `[A, B]`. `cat(3, A, B)` stacks the arrays as pages of an N-D array: two 2-by-2 matrices give a 2-by-2-by-2 array. The sizes must agree in every dimension but `dim`, or it stops with "Dimensions of arrays being concatenated are not consistent."

From the third dimension up, `cat` joins numeric, logical and cell arrays. For cells, `cat(3, {1, 2}, {3, 4})` is a 1-by-2-by-2 cell array; struct arrays join the same way. `[c1, c2]` and `[c1; c2]` of N-D cells add along dimension 2 or 1 and keep the other dimensions: two `cell(2, 0, 3)` give a 2-by-0-by-3 cell array. An N-D cell cannot be transposed ("Transpose on ND array is not defined."); use `permute`.

An empty cell takes part with its size: `cat(1, cell(2, 0), cell(2, 0))` is 4-by-0, and joining it with a cell of another size (`[cell(2, 0), {1}]`) stops with "Dimensions of arrays being concatenated are not consistent." Only a 0-by-0 cell, `{}`, joins as nothing. The same holds for numbers: `[zeros(2, 0), 1]` stops, `[zeros(2, 0), ones(2, 1)]` is 2-by-1, and only `[]` joins as nothing.

## Example

```matlab
P = cat(3, [1 2; 3 4], [5 6; 7 8]);
size(P)
P(:, :, 2)
```

## See also

[permute](permute) · [squeeze](squeeze) · [reshape](reshape) · [repmat](repmat)
