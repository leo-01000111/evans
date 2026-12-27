# pretty

Print a symbolic expression as on paper.

## Syntax

    pretty(f)

## Description

`pretty(f)` prints fractions with a bar and powers raised, in plain characters.

## Example

```matlab
syms s
pretty((s + 1)/(s^2 + 2))
```

## See also

[latex](latex) · [simplify](simplify)
