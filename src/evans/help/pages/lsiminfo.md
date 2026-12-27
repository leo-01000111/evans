# lsiminfo

When a response settles, and its extremes, from the samples.

## Syntax

    S = lsiminfo(y, t)
    S = lsiminfo(y, t, yfinal)
    S = lsiminfo(y, t, yfinal, yinit)
    S = lsiminfo(..., 'SettlingTimeThreshold', ST)

## Description

`lsiminfo` measures any response, such as an [lsim](lsim) or [impulse](impulse) one or data from a test, where [stepinfo](stepinfo) assumes a step. `yfinal` is the value it settles to (the last sample unless given) and `yinit` where it started (0 unless given).

- `SettlingTime`: after it the error `|y - yfinal|` stays within 2 % of `|yfinal - yinit|`. `NaN` if it never does.
- `TransientTime`: the same with 2 % of the largest error, which also works when `yfinal` equals `yinit`.
- `Peak`, `PeakTime`: the largest distance from `yinit`, and when.
- `Min`, `MinTime`, `Max`, `MaxTime`: the extremes of `y` itself.

`ST` replaces the 2 %, as a fraction. A matrix `y` with one response per column gives one struct per column.

## Example

```matlab
[y, t] = impulse(tf(1, [1 1 2]));
S = lsiminfo(y, t, 0)
```

## See also

[stepinfo](stepinfo) · [lsim](lsim) · [impulse](impulse) · [initial](initial)
