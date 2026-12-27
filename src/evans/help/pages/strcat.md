# strcat

Join texts end to end.

## Syntax

    s = strcat(s1, s2, ...)

## Description

Blanks at the end of a character vector are dropped, so `strcat('a ', 'b')` is `'ab'`. To keep them use square brackets, `['a ' 'b']`. With a cell array each cell is joined.

## Example

```matlab
strcat('K', num2str(3))
strcat({'x', 'y'}, '_ref')
```

## See also

[strjoin](strjoin) · [sprintf](sprintf) · [num2str](num2str)
