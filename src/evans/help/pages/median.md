# median

Middle value.

## Syntax

    m = median(X)
    m = median(X, dim)
    m = median(..., 'omitnan')

## Description

The middle value of the sorted elements, or the mean of the two in the middle. A matrix gives one value per column. One wild measurement hardly moves it, unlike the [mean](mean).

## Example

```matlab
median([3 1 100 2])
```

## See also

[mean](mean) · [std](std)
