# randi

Random integers, uniformly distributed.

## Syntax

    X = randi(imax)
    X = randi(imax, n)
    X = randi(imax, m, n)
    X = randi(imax, [m n])
    X = randi([imin imax], ...)

## Description

`randi(imax)` returns one random integer between 1 and `imax`. `randi(imax, n)` returns an `n`-by-`n` matrix, `randi(imax, m, n)` an `m`-by-`n` one. `randi([imin imax], ...)` draws from `imin` to `imax` instead. The values are doubles; end with a class such as `'int8'` for another one.

[rng](rng) seeds the generator. The numbers for a given seed are MATLAB's.

## Example

```matlab
rng(42);
rolls = randi(6, 1, 10)
```

## See also

[rand](rand) · [randperm](randperm) · [rng](rng)
