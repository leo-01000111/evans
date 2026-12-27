# histcounts

How many values fall in each bin.

## Syntax

    n = histcounts(x)
    n = histcounts(x, nbins)
    n = histcounts(x, edges)
    [n, edges, bin] = histcounts(...)
    ... = histcounts(..., 'Normalization', 'probability')

## Description

A bin holds its left edge and not its right one; the last bin holds both. `bin` says which bin each value is in, 0 for none. The other options are `'NumBins'`, `'BinWidth'`, `'BinLimits'` and `'BinEdges'`. [histogram](histogram) draws the same counts.

## Example

```matlab
[n, edges, bin] = histcounts([1 2 2 3 5], [0 2 4 6])
```

## See also

[histogram](histogram) · [discretize](discretize) · [accumarray](accumarray)
