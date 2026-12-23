# integral3

The integral of a function of three variables.

## Syntax

    q = integral3(f, xmin, xmax, ymin, ymax, zmin, zmax)

## Description

The limits of `y` may be functions of `x`, and those of `z` functions of `x` and `y`.

## Example

```matlab
q = integral3(@(x, y, z) x.*y.*z, 0, 1, 0, 1, 0, 1)
```

## See also

[int](int)
