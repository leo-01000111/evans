# isa

Whether a value belongs to a class.

## Syntax

    tf = isa(x, 'class')

## Description

The class can be an exact one, such as `'double'`, or a group: `'numeric'`, `'float'` or `'integer'`. `isa(G, 'lti')` is true for any linear model.

## Example

```matlab
isa(3, 'float')
isa(int8(3), 'integer')
isa(tf(1, [1 1]), 'lti')
```

## See also

[isnumeric](isnumeric) · [isobject](isobject)
