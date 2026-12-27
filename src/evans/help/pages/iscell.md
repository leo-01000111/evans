# iscell

Whether a value is a cell array.

## Syntax

    tf = iscell(x)

## Description

`iscell(x)` is true for a cell array, an empty one included. [iscellstr](iscellstr) also asks for text in every cell.

## Example

```matlab
iscell({1, 'a'})
iscell([1 2])
```

## See also

[iscellstr](iscellstr) · [isstruct](isstruct) · [class](class)
