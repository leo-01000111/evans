# str2num

Evaluate text as an array.

## Syntax

    x = str2num(s)
    [x, ok] = str2num(s)

## Description

`str2num('[1 2; 3 4]')` is a matrix. The text runs as code, so do not use it on text from somebody else; [str2double](str2double) reads a single number safely.

## Example

```matlab
A = str2num('[1 2; 3 4]')
```

## See also

[str2double](str2double) · [num2str](num2str) · [eval](eval)
