# fimplicit

Plot the curve where a function is zero.

## Syntax

    fimplicit(f)
    fimplicit(f, [xmin xmax ymin ymax])

## Description

`f` is a function handle, or a symbolic expression or equation.

## Example

```matlab
fimplicit(@(x, y) x.^2 + y.^2 - 4, [-3 3])
```

## See also

[fcontour](fcontour)
