# pathsep

The character that separates folders in a path.

## Syntax

    c = pathsep

## Description

`pathsep` is `;` on Windows and `:` on other systems. [path](path), [addpath](addpath) and [genpath](genpath) use it to join folders into one text.

## Example

```matlab
c = pathsep;
length(c)
```

Prints 1.

## See also

[filesep](filesep) · [path](path) · [genpath](genpath)
