# piecewise

A formula that depends on a condition.

## Syntax

    f = piecewise(cond1, val1, cond2, val2, ..., otherwise)

## Description

The first condition that holds decides. Without `otherwise` the value is NaN when none does.

## Example

```matlab
syms x
f = piecewise(x < 0, -1, x > 0, 1, 0);
y = subs(f, x, 3)
```

## See also

[index](index)
