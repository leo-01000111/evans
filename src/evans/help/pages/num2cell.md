# num2cell

Put each element of an array in a cell.

## Syntax

    C = num2cell(A)
    C = num2cell(A, dim)

## Description

`num2cell(A, 2)` puts each row in one cell, and `num2cell(A, 1)` each column.

## Example

```matlab
num2cell([1 2; 3 4])
```

## See also

[cell](cell) · [cell2mat](cell2mat) · [mat2cell](mat2cell)
