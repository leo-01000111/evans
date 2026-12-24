# training

The rows of a partition to fit with.

## Syntax

    idx = training(c)
    idx = training(c, k)

## Description

`training` gives a logical column, true for the observations that are in the training set `k` of a [cvpartition](cvpartition) `c`. `k` is 1 when it is left out.

## Example

```matlab
c = cvpartition(10, 'KFold', 5);
sum(training(c, 2))
```

## See also

[cvpartition](cvpartition) · [test](test)
