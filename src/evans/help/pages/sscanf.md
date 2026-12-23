# sscanf

Read numbers out of text.

## Syntax

    A = sscanf(str, fmt)
    A = sscanf(str, fmt, sz)
    [A, n] = sscanf(...)

## Description

`fmt` is repeated until the text ends or stops matching.

## Example

```matlab
A = sscanf('1.5,2.5,3', '%f,')
```

## See also

[sprintf](sprintf)
