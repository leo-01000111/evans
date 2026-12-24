# cvpartition

Split observations into training and test sets.

## Syntax

    c = cvpartition(n, 'KFold', k)
    c = cvpartition(n, 'HoldOut', p)
    c = cvpartition(n, 'LeaveOut')
    c = cvpartition(group, ...)

## Description

`cvpartition` puts `n` observations in sets at random. `'KFold'` makes `k` sets, each used once for testing; `'HoldOut'` keeps a fraction `p`, or a number, for testing; `'LeaveOut'` tests on one observation at a time.

With `group`, the class of each observation, every set has the classes in about the same proportions. [training](training) and [test](test) give the rows of a set. `c.NumTestSets`, `c.TrainSize` and `c.TestSize` describe them.

The rows drawn differ from MATLAB's for the same seed.

## Example

```matlab
c = cvpartition(20, 'HoldOut', 0.3);
x = (1:20)';
xTrain = x(training(c));
xTest = x(test(c));
```

## See also

[training](training) · [test](test) · [randperm](randperm)
