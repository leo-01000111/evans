# splitlines

One entry for each line of a text.

## Syntax

    c = splitlines(str)

## Description

`splitlines` cuts `str` at every line end and gives a column: a string array for a string, a cell array for a character vector. An empty line stays as an empty entry. Line ends of Windows files count as one.

A column of texts with the same number of lines gives one row for each text.

## Example

```matlab
report = sprintf('Kp = 2\nKi = 0.5\nKd = 0.1');
c = splitlines(report)
```

## See also

[strsplit](strsplit) · [strjoin](strjoin) · [sprintf](sprintf) · [fileread](fileread)
