# latex

A symbolic expression as LaTeX.

## Syntax

    s = latex(f)

## Description

`latex(f)` is text to paste into a report or into a `text` or `title` with the LaTeX interpreter.

## Example

```matlab
syms s
latex((s + 1)/(s^2 + 2*s + 2))
```

## See also

[pretty](pretty) · [title](title) · [text](text)
