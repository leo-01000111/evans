# gcf

The number of the current figure.

## Syntax

    n = gcf

## Description

`gcf` returns the number of the current figure: the one [figure](figure)`(n)` last selected, the one the last plot drew into, or the tab you selected in the figure area. When no figure is open it returns the number the next one would get.

The result is the figure's handle, which [exportgraphics](exportgraphics) and `saveas` take; `f = gcf; f.Name = 'Bode'` sets a property of it.

## Example

```matlab
plot(1:3)
plot(1:4)
figure(1)
n = gcf
```

## See also

[figure](figure) · [close](close) · [clf](clf)
