# findobj

Find graphics objects by a property.

## Syntax

    h = findobj(ax, 'Type', 'line')
    h = findobj('Tag', name)

## Description

Properties are read and set with the dot, `h.LineWidth = 2`, or with `get` and `set`. `delete(h)` removes an object.

## Example

```matlab
plot(1:3);
h = findobj(gca, 'Type', 'line');
h.LineWidth = 2;
```

## See also

[plot](plot)
