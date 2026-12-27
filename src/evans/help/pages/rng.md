# rng

Seed or save the random number generator used by rand, randn, randi and randperm.

## Syntax

    rng(seed)
    rng('default')
    rng('shuffle')
    rng(seed, 'twister')
    s = rng
    rng(s)

## Description

Seed 0 is MATLAB's default generator state, so `rng(0)` and `rng('default')` followed by `rand(1,3)` give 0.8147, 0.9058, 0.1270.

`rng(seed)` seeds the generator with a non-negative integer below 2^32, so that what follows repeats: `rng(1); a = rand; rng(1); b = rand;` gives `a == b`. `rng('default')` is seed 0; `rng('shuffle')` seeds from the clock.

`s = rng` returns the current settings as a struct with fields `Type`, `Seed` and `State`, and `rng(s)` restores them, so the stream continues from where `s` was taken. `sprev = rng(seed)` returns the settings before the change.

`rand` uses the generator that is MATLAB's default, the Mersenne Twister. `randi` and `randperm(n)` give MATLAB's numbers for a seed too. `randn` and `randperm(n, k)` repeat with a seed, but their numbers are not MATLAB's. Only the `'twister'` generator is supported.

## Example

```matlab
rng(7);
a = rand(1, 3);
rng(7);
b = rand(1, 3);
all(a == b)
```

## See also

[rand](rand) · [randi](randi) · [randperm](randperm)
