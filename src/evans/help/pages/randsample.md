# randsample

Draw values at random.

## Syntax

    y = randsample(n, k)
    y = randsample(x, k)
    y = randsample(x, k, true)

## Description

`randsample(n, k)` draws `k` different whole numbers from 1 to `n`; `randsample(x, k)` draws from the values in `x`. With `true` a value may come more than once.

## Example

```matlab
y = randsample(49, 6)
```

## See also

[randperm](randperm) · [randi](randi) · [rng](rng)
