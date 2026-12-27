# isoutlier

Which values lie far from the others.

## Syntax

    tf = isoutlier(x)

## Description

`isoutlier(x)` marks each value that is more than three scaled median absolute deviations away from the median, for each column of a matrix. [rmoutliers](rmoutliers) removes them.

## Example

```matlab
isoutlier([1 2 1 50 2])
```

## See also

[rmoutliers](rmoutliers) · [median](median) · [std](std)
