# randn

Normally distributed random numbers.

## Syntax

    X = randn
    X = randn(n)
    X = randn(m, n)

## Description

Numbers from the normal distribution with mean 0 and standard deviation 1. For another mean and deviation write `mu + sigma*randn(m, n)`. Call `rng(0)` first to get the same numbers every time; they are not the ones MATLAB gives.

## Example

```matlab
rng(0)
x = 5 + 0.1*randn(1, 1000);
mean(x)
```

## See also

[rand](rand) · [rng](rng) · [randi](randi)
