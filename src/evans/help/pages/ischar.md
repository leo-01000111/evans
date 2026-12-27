# ischar

Whether a value is a character vector.

## Syntax

    tf = ischar(x)

## Description

True for text in single quotes. Text in double quotes is a string: [isstring](isstring) is true for that.

## Example

```matlab
ischar('abc')
ischar("abc")
```

## See also

[isstring](isstring) · [iscellstr](iscellstr) · [isnumeric](isnumeric)
