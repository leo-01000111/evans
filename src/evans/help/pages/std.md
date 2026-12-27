# std

Standard deviation.

## Syntax

    s = std(X)
    s = std(X, 1)
    s = std(X, w, dim)
    s = std(..., 'omitnan')

## Description

For a vector, `std(X)` is the square root of the mean squared distance from the mean, divided by `n - 1`. `std(X, 1)` divides by `n`. A matrix gives one value per column; `std(X, 0, 2)` one per row. `'omitnan'` leaves missing values out.

Evans does not take a vector of weights.

## Example

```matlab
std([2 4 4 4 5 5 7 9])
std([2 4 4 4 5 5 7 9], 1)
```

## See also

[var](var) · [mean](mean) · [median](median)
