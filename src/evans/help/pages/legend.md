# legend

Name the curves on the current axes, in the order they were drawn.

## Syntax

    legend(label1, label2, ...)
    legend({label1, label2, ...})
    legend(..., 'Location', loc)

## Description

`legend('a', 'b')` gives the first curve on the current axes the label `a`, the second `b`, and so on, and the figure shows them in a legend box. The labels can also be passed as one cell array. Extra labels beyond the number of curves are ignored; curves without a label keep the one they had.

A system plot such as [step](step) or [bode](bode) already labels each curve with the system's name, so a legend appears without calling `legend`. Calling it replaces those names. On a Bode plot the labels apply to the magnitude and phase curves together.

`'Location'` places the legend: `'northeast'` (the default), `'north'`, `'northwest'`, `'west'`, `'southwest'`, `'south'`, `'southeast'`, `'east'`, or `'best'`, where it covers the fewest points. With `outside` added, as in `'eastoutside'`, a saved PDF has it beside the axes; on screen it stays just inside them. The labels are read as TeX, so `x_1` has a subscript; `'Interpreter', 'none'` shows them as typed. Other name-value pairs, such as `'FontSize', 9`, are accepted and ignored. `legend off` hides the legend and `legend show` brings it back.

Call `legend` after the curves are drawn: on the same line, later in the script, or at a later prompt.

## Example

```matlab
G = tf(1, [1 1]);
step(G, feedback(G, 1)); legend('open loop', 'unity feedback')
```

## See also

[plot](plot) · [hold](hold) · [title](title) · [step](step)
