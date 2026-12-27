# symvar

The variables in a symbolic expression.

## Syntax

    v = symvar(f)

## Description

`symvar(f)` is a row of the symbolic variables that `f` depends on, in alphabetical order.

## Example

```matlab
syms a b x
symvar(a*x + b)
```

## See also

[syms](syms) · [sym](sym) · [subs](subs)
