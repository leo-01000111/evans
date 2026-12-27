# taylor

The Taylor polynomial of a symbolic expression.

## Syntax

    T = taylor(f, x)
    T = taylor(f, x, a)
    T = taylor(f, x, 'Order', n)

## Description

`taylor(f, x)` is the polynomial that matches `f` near `x = 0`, or near `a`. `'Order'` is the first power left out, 6 by default, so `'Order', 4` keeps powers up to 3. It is how a nonlinear equation is made linear near a working point: `'Order', 2`.

## Example

```matlab
syms x
taylor(sin(x), x, 'Order', 4)
taylor(sqrt(x), x, 4, 'Order', 2)
```

## See also

[diff](diff) · [limit](limit) · [series](series) · [subs](subs)
