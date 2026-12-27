# bsxfun

Apply a function to arrays of matching sizes.

## Syntax

    C = bsxfun(@fun, A, B)

## Description

A side of length 1 is repeated to fit the other array. The operators do so by themselves, so `A + B` is the short form of `bsxfun(@plus, A, B)`.

## Example

```matlab
bsxfun(@plus, [1 2 3], [10; 20])
```

## See also

[arrayfun](arrayfun) · [operators](operators) · [repmat](repmat)
