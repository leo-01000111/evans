# assume

State what is known about a symbolic variable.

## Syntax

    assume(cond)
    assume(x, 'positive')
    assume(x, 'clear')
    assumeAlso(cond)

## Description

`simplify`, `solve`, `int`, `isAlways` and the other functions use it. `assumptions` shows what is assumed. A condition is on one variable, such as `x > 0`.

## Example

```matlab
syms x
assume(x > 0)
y = simplify(sqrt(x^2))
```

## See also

[simplify](simplify) · [solve](solve)
