# strip

Remove spaces, or another character, from the ends.

## Syntax

    s = strip(str)
    s = strip(str, side)
    s = strip(str, side, c)

## Description

`side` is `'left'`, `'right'` or `'both'`.

## Example

```matlab
s = strip("xxabxx", "left", "x")
```

## See also

[strtrim](strtrim)
