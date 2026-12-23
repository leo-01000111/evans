# mad

The mean or median absolute deviation.

## Syntax

    y = mad(x)
    y = mad(x, 1)

## Description

With 1 the median of the distances to the median, without it the mean of those to the mean.

## Example

```matlab
y = mad([1 2 3 10], 1)
```

## See also

[iqr](iqr) · [var](var)
