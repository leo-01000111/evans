# animatedline

A line that grows point by point.

## Syntax

    h = animatedline
    addpoints(h, x, y)

## Description

`clearpoints(h)` empties it and `[x, y] = getpoints(h)` reads it.

## Example

```matlab
h = animatedline;
for k = 1:20
    addpoints(h, k, k^2)
end
```

## See also

[plot](plot)
