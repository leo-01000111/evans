# medfilt1

A median filter.

## Syntax

    y = medfilt1(x, n)

## Description

Each value becomes the median of the `n` (3) around it, with zeros beyond the ends. It takes out single wrong samples and keeps edges sharp.

## Example

```matlab
medfilt1([1 9 2 3 8], 3)
```

## See also

[filter](filter) · [median](median) · [isoutlier](isoutlier)
