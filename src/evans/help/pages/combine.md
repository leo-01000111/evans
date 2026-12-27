# combine

Join products and powers into one term.

## Syntax

    g = combine(f)
    g = combine(f, 'sincos')

## Description

`combine(f)` joins powers of the same base. With `'sincos'` products of sines and cosines become sines and cosines of sums.

## Example

```matlab
syms x
combine(sin(x)*cos(x), 'sincos')
```

## See also

[simplify](simplify) · [expand](expand) · [rewrite](rewrite)
