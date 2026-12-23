# axes

Make axes, or choose the ones to draw on.

## Syntax

    ax = axes
    ax = axes('Position', [x y w h])
    axes(ax)

## Description

The position is in fractions of the figure, from its lower left corner. `ax.XLim`, `ax.FontSize`, `ax.Color` and the other properties change the axes.

## Example

```matlab
plot(1:10)
ax = axes('Position', [0.6 0.2 0.25 0.25]);
plot(ax, rand(1, 5))
```

## See also

[subplot](subplot)
