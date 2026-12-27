# isscalar

Whether a value is a single element.

## Syntax

    tf = isscalar(x)

## Description

`isscalar(x)` is true for a value of size 1 by 1: a number, one character, a structure, a cell of one.

## Example

```matlab
isscalar(5)
isscalar([1 2])
```

## See also

[isvector](isvector) · [isempty](isempty) · [numel](numel)
