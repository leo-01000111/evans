# cell

An empty cell array of a given size.

## Syntax

    C = cell(n)
    C = cell(m, n)

## Description

A cell array holds anything in each of its cells. `cell(n)` is `n`-by-`n`; every cell holds `[]` until something is assigned with braces, `C{k} = value`.

## Example

```matlab
C = cell(1, 3);
C{2} = 'two';
C
```

## See also

[num2cell](num2cell) · [cell2mat](cell2mat) · [cellfun](cellfun)
