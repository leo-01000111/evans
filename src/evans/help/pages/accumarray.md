# accumarray

Add up the values that share a subscript.

## Syntax

    A = accumarray(subs, vals)
    A = accumarray(subs, vals, sz, fun, fill)

## Description

`accumarray(subs, vals)` puts each element of `vals` into the element of `A` its row of `subs` names, and adds up those that land in the same place. `sz` sets the size of `A` (`[]` for as large as needed), `fun` replaces the sum by another function such as `@max`, and `fill` replaces the 0 of elements nothing landed in. When `fun` returns a cell, so does `accumarray`.

## Example

```matlab
subs = [1; 2; 1; 4];
vals = [10; 20; 30; 40];
A = accumarray(subs, vals)
```

## See also

[sum](sum)
