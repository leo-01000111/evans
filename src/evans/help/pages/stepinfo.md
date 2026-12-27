# stepinfo

Rise time, settling time, overshoot and the other numbers that describe a step response.

## Syntax

    S = stepinfo(sys)
    S = stepinfo(y, t)
    S = stepinfo(y)
    S = stepinfo(y, t, yfinal)
    S = stepinfo(y, t, yfinal, yinit)
    S = stepinfo(___, 'SettlingTimeThreshold', ST, 'RiseTimeLimits', RT)

## Description

`S = stepinfo(sys)` simulates the unit step response of `sys` (a `tf`, `zpk` or `ss` model) and returns a struct with these fields:

- `RiseTime`: time to go from 10 % to 90 % of the final value.
- `SettlingTime`: time after which the response stays within 2 % of the final value. `TransientTime` holds the same number.
- `SettlingMin`, `SettlingMax`: the smallest and largest values after the response has first reached 90 % of the final value.
- `Overshoot`: how far the peak goes past the final value, in percent.
- `Undershoot`: how far the response first goes the wrong way (a right half-plane zero does this), in percent of the final value like `Overshoot`; 0 if it never does.
- `Peak`, `PeakTime`: the largest value of `|y|` and when it happens.
- `SteadyState`: the final value.

All of them are measured on the response divided by its final value, so a model with negative DC gain gives `Overshoot` 0 and a positive `RiseTime`. For a discrete model `SteadyState` is the exact DC gain.

For a model with several inputs or outputs `S` is a struct array: `S(i, j)` describes output `i` for a step in input `j`.

The simulation runs long enough for the response to settle: if the default time span ends before it has, Evans doubles the span and tries again.

`S = stepinfo(y, t)` computes the same fields from a response you already have, such as the outputs of [step](step) or [lsim](lsim). `y` is a vector with one sample per time in `t`; a matrix `y` holds one response per column and gives one struct for each. `stepinfo(y)` uses the sample index `0, 1, 2, ...` as the time.

`yfinal` is the final value the response is measured against, instead of the last sample, and `yinit` (0 if not given) the value it starts from. `'SettlingTimeThreshold'` sets the settling band as a fraction (0.02) and `'RiseTimeLimits'` the two fractions of the way from `yinit` to `yfinal` that the rise time is measured between (`[0.1 0.9]`). A time that the samples never reach is `NaN`.

For a system that does not settle (a pole in the right half-plane or on the imaginary axis, an integrator included, or outside the unit circle for a discrete model), every field is `NaN` except `Peak` and `PeakTime`, which are `Inf`, as in MATLAB.

## Example

```matlab
G = tf(4, [1 2 4]);
S = stepinfo(G)
fprintf('Overshoot %.1f %%, settles in %.2f s\n', S.Overshoot, S.SettlingTime)
```

## See also

[step](step) · [damp](damp) · [dcgain](dcgain) · [errconst](errconst) · [lsim](lsim)
