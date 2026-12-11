# strvcat

Stack text into a character matrix, leaving out empty texts.

## Syntax

    S = strvcat(t1, t2, ...)

## Description

`strvcat` puts each text on its own row of a character matrix and pads the short rows with blanks. It is `char` without the blank rows: an empty text (`''`) adds no row, where `char` makes it a row of blanks. A cell array adds one row per element, and a number is read as a character code.

## Example

```matlab
A = strvcat('a', '', 'bcd');   % 2-by-3
B = char('a', '', 'bcd');      % 3-by-3
size(A)
```

## See also

[blanks](blanks) · [strtrim](strtrim) · [strtok](strtok)
