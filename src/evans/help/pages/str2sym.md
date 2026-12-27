# str2sym

Read a symbolic expression from text.

## Syntax

    f = str2sym(text)

## Description

`str2sym(text)` reads the text as an expression; its letters become symbolic variables without [syms](syms).

## Example

```matlab
f = str2sym('x^2 + 1')
subs(f, 'x', 3)
```

## See also

[sym](sym) · [syms](syms) · [subs](subs)
