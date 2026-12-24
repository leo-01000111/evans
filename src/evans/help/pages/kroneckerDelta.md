# kroneckerDelta

1 where two values are equal, else 0.

## Syntax

    kroneckerDelta(m)
    kroneckerDelta(m, n)

## Description

`kroneckerDelta(m, n)` is 1 where `m == n` and 0 elsewhere; `n` is 0 when left out. With a symbolic input the result is symbolic.

## Example

```matlab
syms k
f = kroneckerDelta(k, 2);
subs(f, k, 2)
```

## See also

[syms](syms)
