# balreal

A state-space model with balanced states.

## Syntax

    sysb = balreal(sys)
    [sysb, g, T, Ti] = balreal(sys)

## Description

Both Gramians of `sysb` are `diag(g)`. States with a small entry in `g` matter little, and `balred` drops them. `sys` must be stable and minimal.

## Example

```matlab
G = ss([-1 0; 0 -5], [1; 1], [1 1], 0);
[Gb, g] = balreal(G);
g
```

## See also

[balred](balred) · [gram](gram)
