# mat2cell

Cut a matrix into blocks, one to a cell.

## Syntax

    C = mat2cell(A, r, c)

## Description

`r` lists how many rows each block has and `c` how many columns. They must add up to the size of `A`. `cell2mat` puts the blocks back together.

## Example

```matlab
C = mat2cell(magic(4), [2 2], [3 1])
```

## See also

[cell2mat](cell2mat)
