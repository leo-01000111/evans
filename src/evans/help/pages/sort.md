# sort

Sort the elements of a vector, or each column of a matrix, in ascending or descending order.

## Syntax

    B = sort(A)
    B = sort(A, dim)
    B = sort(A, 'descend')
    B = sort(A, dim, 'descend')
    [B, I] = sort(A, ...)

## Description

`sort(A)` returns the elements of a vector in ascending order, with the same orientation as `A`. For a matrix it sorts each column on its own.

`sort(A, 'descend')` sorts from largest to smallest. `'ascend'` is the default and can be given explicitly. Any other text stops with "Sorting direction must be 'ascend' or 'descend'." A char vector is sorted by character code and stays text: `sort('cab')` is `'abc'`.

A cell array of char vectors (or a string array) is sorted by character code and stays a cell array: `sort({'b', 'a'})` is `{'a', 'b'}`, `'descend'` and `dim` work, and `[B, I] = sort(C)` returns the order. A cell holding anything but text stops with "Input argument must be a cell array of character vectors." An empty cell keeps its size, and an N-D cell is sorted along its first dimension that is not 1 (or along `dim`). A struct array cannot be sorted: it stops with "Undefined function 'sort' for input arguments of type 'struct'."

`[B, I] = sort(A)` also returns the index vector, so that `B` equals `A(I)` for a vector. Equal elements keep their original order.

`sort(A, dim)` sorts along dimension `dim`: `1` sorts each column, `2` sorts each row.

Complex values are ordered by magnitude, and values of equal magnitude by their angle from -pi to pi, as in MATLAB: `sort([-3 1+1i 2])` is `[1+1i 2 -3]`.

`sort` of a char matrix sorts each column by character code and stays text.

## Example

```matlab
Ts = [0.8 2.4 1.1 3.0];
[s, k] = sort(Ts, 'descend')
```

## See also

[max](max) · [min](min) · [find](find) · [pole](pole) · [roots](roots)
