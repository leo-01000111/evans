# mat2str

A matrix written as text that can be run.

## Syntax

    s = mat2str(A)
    s = mat2str(A, n)
    s = mat2str(A, 'class')

## Description

`mat2str(A)` writes a matrix with its brackets, such as `[1 2;3 4.5]`, so that [eval](eval) gives it back. Numbers have 15 significant digits, or `n`. With `'class'` the name of a type other than double is written too.

## Example

```matlab
mat2str([1 2; 3 4.5])
mat2str(pi, 4)
```

## See also

[num2str](num2str) · [int2str](int2str) · [sprintf](sprintf) · [eval](eval)
