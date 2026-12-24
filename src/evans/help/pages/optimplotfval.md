# optimplotfval

Plot the value of a search at each iteration.

## Syntax

    options = optimset('PlotFcns', @optimplotfval)

## Description

Given to [fminsearch](fminsearch) as `'PlotFcns'`, `optimplotfval` plots the best value found against the iteration. Evans draws the plot once, when the search is over.

Your own function `stop = f(x, optimValues, state)` works too; `optimValues` has the fields `iteration`, `fval`, `funccount` and `procedure`, of which the last two are not filled in. Its answer does not stop the search.

## Example

```matlab
options = optimset('PlotFcns', @optimplotfval);
x = fminsearch(@(x) (x - 2)^2, 0, options)
```

## See also

[fminsearch](fminsearch)
