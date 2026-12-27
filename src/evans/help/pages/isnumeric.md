# isnumeric

Whether a value is a number or an array of numbers.

## Syntax

    tf = isnumeric(x)

## Description

True for `double`, `single` and the integer types; false for text, logical values, cells and models.

## Example

```matlab
isnumeric([1 2 3])
isnumeric('3')
```

## See also

[isa](isa) · [ischar](ischar) · [isfloat](isfloat)
