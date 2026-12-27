# ttest2

Whether two samples have different means.

## Syntax

    [h, p] = ttest2(x, y)

## Description

`h` is 1 when the difference is significant at 5 %, and `p` the probability of one at least as large by chance. Both samples are taken to have the same variance.

## Example

```matlab
[h, p] = ttest2([5.1 4.9 5.3 5.0], [5.6 5.8 5.5 5.9])
```

## See also

[ttest](ttest) · [mean](mean) · [std](std)
