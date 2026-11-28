# zeros

Array of zeros, of a given number of rows and columns.

## Syntax

    X = zeros
    X = zeros(n)
    X = zeros(m, n)
    X = zeros([m n])

## Description

`zeros(n)` is an n-by-n matrix of zeros. `zeros(m, n)` and `zeros([m n])` give m rows and n columns. With no argument, `zeros` is the scalar 0.

The usual uses are a zero initial state (`x0 = zeros(2, 1)`), a zero feedthrough matrix `D` for [ss](ss), and an array allocated before a loop fills it in.

Three or more sizes make an N-D array: `zeros(2, 2, 2)` is two 2-by-2 pages. A trailing size of 1, as in `zeros(2, 3, 1)`, is dropped and gives a matrix. A class name such as `'int32'`, `'single'` or `'logical'`, or `'like', x`, gives an array of that class: `zeros(2, 'logical')` is a 2-by-2 logical `false`. `ones` takes the same names.

The sizes follow MATLAB's rules: `zeros([])` is an empty 0-by-0 matrix, a column such as `zeros([1;2;3])` reads as `[1 2 3]`, and a negative size counts as 0. A size that is not a whole number stops with "Size inputs must be integers.", a struct, cell or other non-numeric size with "Size inputs must be numeric.", and a vector among several sizes, as in `zeros([1 2], 3)`, with "Size inputs must be scalar." The same rules hold for `ones`, `zeros`, `nan`, `inf`, `true`, `false`, `rand`, `randn`, `eye`, `cell` and `repmat`.

## Example

```matlab
A = [0 1; -2 -3];
B = [0; 1];
x0 = zeros(2, 1)
sys = ss(A, B, eye(2), zeros(2, 1));
```

```matlab
u = [zeros(1, 3), ones(1, 4)]
```

## See also

[ones](ones) · [eye](eye) · [rand](rand) · [size](size) · [repmat](repmat)
