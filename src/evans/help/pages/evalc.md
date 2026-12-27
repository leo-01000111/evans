# evalc

Catch what a command prints.

## Syntax

    s = evalc(code)

## Description

`evalc(code)` runs the text as code and gives what it would have printed.

## Example

```matlab
s = evalc('disp(pi)');
strtrim(s)
```

## See also

[eval](eval) · [disp](disp) · [sprintf](sprintf)
