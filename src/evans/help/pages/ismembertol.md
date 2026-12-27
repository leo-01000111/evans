# ismembertol

Whether values are in a set, up to a tolerance.

## Syntax

    tf = ismembertol(a, b)
    [tf, loc] = ismembertol(a, b, tol)

## Description

Two values are the same when they are closer than `tol` times the largest one. `loc` is where in `b` it was found.

## Example

```matlab
ismembertol(0.1 + 0.2, [0.3 0.4])
```

## See also

[ismember](ismember) · [uniquetol](uniquetol)
