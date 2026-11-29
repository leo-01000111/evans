# filesep

The character that separates folders in a file name.

## Syntax

    c = filesep

## Description

`filesep` is `\` on Windows and `/` on other systems. Use `fullfile` to join names where possible; it uses `filesep` for you.

## Example

```matlab
c = filesep;
length(c)
```

Prints 1.

## See also

[pathsep](pathsep) · `fullfile` · [pwd](pwd)
