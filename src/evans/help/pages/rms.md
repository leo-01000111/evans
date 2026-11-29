# rms

Root mean square.

## Syntax

    y = rms(x)
    y = rms(x, dim)
    y = rms(x, 'all')
    y = rms(..., nanflag)

## Description

`rms(x)` is `sqrt(mean(abs(x).^2))` along the working dimension: down each column of a matrix, along a vector. `dim` picks the dimension; `'all'` or a vector of dimensions such as `[1 2]` reduces several at once. A `NaN` makes the result `NaN` unless `'omitnan'` is given.

For a sine of amplitude `A` the RMS value is `A/sqrt(2)`.

## Example

```matlab
t = linspace(0, 1, 1000);
rms(sin(2*pi*5*t))
```

## See also

[mean](mean) · [vecnorm](vecnorm)
