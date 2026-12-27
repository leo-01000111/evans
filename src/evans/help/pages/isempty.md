# isempty

Whether an array has no elements.

## Syntax

    tf = isempty(A)

## Description

True for `[]`, `''`, `{}` and any array with a dimension of size 0. An array of zeros is not empty.

## Example

```matlab
isempty([])
isempty(find([1 2 3] > 5))
```

## See also

[numel](numel) · [size](size) · [isnan](isnan)
