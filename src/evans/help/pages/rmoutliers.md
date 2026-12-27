# rmoutliers

The data without the values far from the others.

## Syntax

    y = rmoutliers(x)

## Description

`rmoutliers(x)` leaves out what [isoutlier](isoutlier) marks. From a matrix it removes every row that has one.

## Example

```matlab
rmoutliers([1 2 1 50 2])
```

## See also

[isoutlier](isoutlier) · [median](median)
