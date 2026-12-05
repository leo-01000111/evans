# max

Largest element of a vector, the largest of each column of a matrix, or the larger of two arrays element by element.

## Syntax

    M = max(A)
    [M, I] = max(A)
    M = max(A, B)
    M = max(A, [], dim)
    [M, I] = max(A, [], dim)
    M = max(A, [], vecdim)
    M = max(A, [], 'all')
    M = max(..., nanflag)

## Description

`max(A)` for a vector returns its largest element. For a matrix it returns a row vector holding the largest element of each column.

`[M, I] = max(A)` also returns the index of the maximum: for a vector the position in the vector, for a matrix the row of each column's maximum. When the maximum appears more than once, `I` points to the first one.

`max(A, B)` compares two arrays element by element and returns the larger of each pair. One of them can be a scalar, so `max(x, 0)` clips negative values to zero.

`max(A, [], dim)` works along dimension `dim`: `1` down the columns, `2` along each row (the result is then a column vector).

`NaN` elements are ignored by default, in a vector, along a row or a column, and in `max(A, B)` (`max(NaN, 1)` is 1); `'omitnan'` says so and changes nothing. The flags go after an empty second argument, `max(A, [], 'omitnan')`; `max(A, 'omitnan')` stops with "Invalid data type. Second argument must be numeric or logical." instead of comparing `A` with the letters' codes. `'includenan'` lets a `NaN` win instead: the result is `NaN` wherever a `NaN` is met, and its index is the first one. Complex elements are compared by magnitude. `max(A, [], 'all')` looks at every element; its second output is then a linear index. `max(A, [], [1 2])` takes the largest over several dimensions at once (only the first output; `[M, I] = max(A, [], vecdim)` is not supported).

## Example

```matlab
G = tf(4, [1 2 4]);
[y, t] = step(G);
[peak, k] = max(y);
fprintf('Peak %.3f at t = %.2f s\n', peak, t(k))
```

## See also

[min](min) · [sort](sort) · [find](find) · [stepinfo](stepinfo) · [abs](abs)
