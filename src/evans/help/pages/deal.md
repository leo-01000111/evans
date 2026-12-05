# deal

Copy inputs to outputs.

## Syntax

    [A, B, ...] = deal(X)
    [A, B, ...] = deal(X1, X2, ...)

## Description

`[A, B] = deal(X)` copies `X` to every output. `[A, B] = deal(X1, X2)` hands out the inputs in order; the number of inputs must then match the number of outputs.

The outputs can be a field of every element of a struct array: `[s.a] = deal(0)` sets `a` in all of them, `[s.a] = deal(4, 5, 6)` sets one each, `[s(2:3).a] = deal(9)` a range, and `[s.a] = c{:}` takes the values from a cell. The same works for a variable that does not exist yet, which becomes a struct array.

## Example

```matlab
[a, b] = deal(1, 2)
[lo, hi] = deal(0)
```

## See also

[cellfun](cellfun) · [arrayfun](arrayfun)
