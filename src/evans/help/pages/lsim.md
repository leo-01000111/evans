# lsim

Response of a dynamic system to an arbitrary input signal u(t), sampled on a time vector you supply.

## Syntax

    lsim(sys, u, t)
    lsim(sys, u, t, x0)
    y = lsim(sys, u, t, ...)
    [y, t] = lsim(sys, u, t, ...)
    [y, t, x] = lsim(sys, u, t, ...)

## Description

`lsim(sys, u, t)` simulates `sys` driven by the input samples `u` at the times `t` and plots the output together with the input (dashed). `sys` can be a `tf`, `zpk` or `ss` model. `t` must be evenly spaced and increasing, as a row or a column; `u` has one row per sample and one column per input, so for a single input it can be a row or a column of the same length as `t`. A model with two inputs takes an `N`-by-2 `u`. An uneven `t` or a `u` of the wrong size stops with a message that starts with `lsim:`.

With an `ss` model a third output `x` is the state at each time, one column per state.

`lsim(sys, u, t, x0)` starts from the initial state `x0` instead of from rest. The state is the one of a state-space model, so give `x0` with an `ss` model, one entry per state. A scalar `0` or `[]` is accepted as zero initial state.

`lsim(sys, u, t, x0, method)` and `lsim(sys, u, t, method)` choose how the input is read between the samples: `'zoh'` holds each sample until the next one, `'foh'` joins the samples with straight lines. Without a method (or with `'auto'`) Evans looks at the input: one that jumps, such as `[0 0 1 1]`, is held, and any other is joined with straight lines. An input jumps when it crosses more than three quarters of its whole range between two samples. Give the method yourself when `u` has only a few samples. Another word is an error.

With output arguments nothing is drawn. `y` is the response with one row per sample and one column per output (a column for one output) and `t` the matching time column.

For a discrete-time model the step of `t` must equal the sample time (another one is an error), and `u` is then the input sequence, one value per sample. `lsim(sysd, u)` with no `t` uses `0, Ts, 2*Ts, ...`.

For the standard test inputs there are shorter commands: [step](step), [impulse](impulse) and [ramp](ramp). For the free response from an initial state with no input use [initial](initial).

## Example

```matlab
G = tf(1, [1 0.5 1]);
t = 0:0.01:20;
u = sin(0.8*t);
lsim(G, u, t)
y = lsim(G, u, t);
fprintf('Output amplitude near the end: %.3f\n', max(abs(y(end-800:end))))
```

## See also

[step](step) · [impulse](impulse) · [initial](initial) · [ramp](ramp) · [ss](ss)
