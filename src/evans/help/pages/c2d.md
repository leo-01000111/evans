# c2d

Discretises a continuous-time model with sample time Ts, giving the discrete-time model a digital controller or a sampled plant works with.

## Syntax

    sysd = c2d(sys, Ts)
    sysd = c2d(sys, Ts, method)
    sysd = c2d(sys, Ts, 'tustin', wp)
    sysd = c2d(sys, Ts, 'prewarp', wp)
    sysd = c2d(sys, Ts, 'tustin', 'PrewarpFrequency', wp)
    sysd = c2d(sys, Ts, options)

## Description

`c2d(sys, Ts)` samples the continuous model `sys` every `Ts` seconds with a zero-order hold (`'zoh'`), which models a D/A converter holding each value for one period. It is exact for piecewise-constant inputs. `Ts` must be positive.

A controller made by [pid](pid) stays a PID, with `Kp`, `Ki`, `Kd` and `Tf`, after `'zoh'` (forward Euler form, with new `Kd` and `Tf` when the derivative is filtered) or `'tustin'` (trapezoidal form, the same gains). The other methods give a plain model, and so does arithmetic on a PID.

`c2d(sys, Ts, method)` picks the discretisation method:

- `'zoh'`: zero-order hold, the default.
- `'foh'`: first-order hold (triangle hold), exact for an input that is piecewise linear between the samples.
- `'tustin'` or `'bilinear'`: the bilinear map from s to z. It maps the left half-plane into the unit disc, so a stable model stays stable, but the frequency axis is warped.
- `'euler'`: forward Euler, `s = (z - 1)/Ts`.
- `'backward_diff'`: backward Euler, `s = (z - 1)/(Ts z)`.
- `'matched'`: matched pole-zero mapping, `z = exp(s Ts)` for every pole and zero.

`c2d(sys, Ts, 'tustin', wp)` prewarps the bilinear map so the discrete response matches the continuous one exactly at the frequency `wp` in rad/s. MATLAB's form works too: `c2d(sys, Ts, c2dOptions('Method', 'tustin', 'PrewarpFrequency', wp))` (see [c2dOptions](c2dOptions)). The methods `'impulse'` and `'least-squares'` are not supported. `c2d` needs a continuous-time model: a model that is already discrete, a plain number or a non-positive `Ts` stops with a message saying so.

A `tf` or `zpk` model comes back as a discrete `tf`, an `ss` model as a discrete `ss`, with the sample time stored in the model. At a fast sample rate the coefficients in z of a transfer function cannot hold the model any more; `c2d` then warns, and `c2d(ss(sys), Ts)` keeps the digits. To simulate a discrete model with [step](step) or [impulse](impulse), give a time vector whose step is `Ts`. [d2c](d2c) goes the other way.

## Example

```matlab
G = tf(1, [1 1]);
Gd = c2d(G, 0.1)
step(G, Gd, 0:0.1:5)
pole(Gd)
```

The sample time must be a positive number. A `c2dOptions` struct may follow the method: `c2d(sys, Ts, 'tustin', c2dOptions('PrewarpFrequency', w))`.

## See also

[c2dOptions](c2dOptions) · [d2c](d2c) · [deadbeat](deadbeat) · [jury](jury) · [step](step) · [pzmap](pzmap)
