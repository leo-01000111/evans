# discretize

Which bin each value is in.

## Syntax

    b = discretize(x, edges)

## Description

`b` is the number of the bin between two `edges` that each value falls in, or `NaN` outside them all. A bin holds its left edge; the last one holds both.

## Example

```matlab
discretize([1 2.5 7], [0 2 5 10])
```

## See also

[histcounts](histcounts) · [histogram](histogram)
