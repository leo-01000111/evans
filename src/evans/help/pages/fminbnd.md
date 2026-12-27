# fminbnd

The lowest point of a function on an interval.

## Syntax

    x = fminbnd(f, a, b)
    [x, fval] = fminbnd(f, a, b)

## Description

`f` takes one number. The search stays between `a` and `b` and finds one minimum, not always the lowest of several.

## Example

```matlab
[x, fval] = fminbnd(@(x) (x - 2)^2 + 1, 0, 5)
```

## See also

[fminsearch](fminsearch) · [fzero](fzero) · [optimset](optimset)
