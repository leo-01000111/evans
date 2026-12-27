# islogical

Whether a value is of the logical type.

## Syntax

    tf = islogical(x)

## Description

`islogical(x)` is true for `true`, `false` and the results of comparisons. The numbers 0 and 1 are not logical.

## Example

```matlab
islogical(3 > 2)
islogical(1)
```

## See also

[true](true) · [false](false) · [isnumeric](isnumeric) · [class](class)
