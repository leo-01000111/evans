# test

The rows of a partition to check with.

## Syntax

    idx = test(c)
    idx = test(c, k)

## Description

`test` gives a logical column, true for the observations that are in the test set `k` of a [cvpartition](cvpartition) `c`. `k` is 1 when it is left out.

## Example

```matlab
c = cvpartition(10, 'KFold', 5);
sum(test(c, 2))
```

## See also

[cvpartition](cvpartition) · [training](training)
