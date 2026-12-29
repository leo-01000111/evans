# step

Step response of a dynamic system: how its output moves after the input jumps from 0 to 1 at t = 0.

## Syntax

    step(sys)
    step(sys, Tfinal)
    step(sys, t)
    step(sys1, sys2, ...)
    step(sys, opts)
    y = step(sys)
    [y, t] = step(sys, ...)

## Description

`step(sys)` plots the unit step response of `sys`, which can be a `tf`, `zpk` or `ss` model. The time span is picked from the slowest pole, long enough to show the response settle.

`step(sys, Tfinal)` simulates from 0 to `Tfinal` seconds. `step(sys, t)` uses the time vector `t` as given, evenly spaced. The step is at t = 0 also when `t` starts later, so `step(sys, 2:0.1:4)` shows that part of the response. A discrete model is simulated on its own sample grid: with no time given the span is picked from its poles, and a `t` you give should hold its own samples, all of them or some, `step(Gd, 0:Ts:5)`.

`step(sys1, sys2, ...)` draws every system on one set of axes, over a shared time span long enough for the slowest of them. Each curve is labelled with its variable name. A line style string such as `'r--'` is accepted and ignored.

`step(sys, opts)` applies plot options made with [timeoptions](timeoptions). Evans uses the `Title`, `XLim` and `YLim` fields; the label and grid fields are accepted and have no effect.

With output arguments nothing is drawn. `y` is the response as a column vector and `t` the matching time column, so `plot(t, y)` draws the same curve. The times are evenly spaced, with as many as it takes to show a fast transient beside a slow one; only when 200 000 would not be enough are they closer together at the start. Ask for outputs one system at a time.

A model with several inputs or outputs is drawn in one panel for each pair, inputs across and outputs down. With output arguments `y` is `N`-by-`ny`-by-`nu`: `y(:, i, j)` is the response of output `i` to a step in input `j`. `[y, t, x] = step(sys)` also returns the states, one column per state, for a state-space model.

For the numbers that describe the curve (rise time, overshoot, settling time) use [stepinfo](stepinfo).

## Example

```matlab
G = tf(4, [1 2 4]);
step(G)
[y, t] = step(G, 5);
fprintf('Final value: %.3f\n', y(end))
```

## See also

[impulse](impulse) · [stepinfo](stepinfo) · [lsim](lsim) · [initial](initial) · [timeoptions](timeoptions)
