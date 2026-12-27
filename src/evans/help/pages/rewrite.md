# rewrite

Write an expression with other functions.

## Syntax

    g = rewrite(f, target)

## Description

`rewrite(f, 'exp')` writes sines, cosines and hyperbolic functions with `exp`. Other targets are names of functions, such as `'sin'`, `'cos'`, `'tan'` or `'log'`.

## Example

```matlab
syms t
rewrite(cos(t), 'exp')
```

## See also

[simplify](simplify) · [combine](combine) · [expand](expand)
