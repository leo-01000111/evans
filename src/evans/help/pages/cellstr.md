# cellstr

Text as a cell array of char vectors.

## Syntax

    C = cellstr(A)

## Description

`A` is a string array, a char matrix, whose rows lose the blanks at their end, or already a cell array.

## Example

```matlab
C = cellstr(["red" "blue"])
```

## See also

[string](string) · [iscellstr](iscellstr)
