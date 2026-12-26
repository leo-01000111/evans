# allmargin

Every stability margin of an open loop, returned as named fields.

## Syntax

    S = allmargin(sys)

## Description

`S = allmargin(sys)` computes the margins of the open loop `sys` and returns them as a struct, so you read each one by name (`S.PhaseMargin`) instead of by position as with [margin](margin). MATLAB's fields come first:

- `GainMargin`: the gain margin as a factor, `Inf` if the phase never crosses -180 degrees.
- `GMFrequency`: the phase crossover frequency in rad/s, where the gain margin is read.
- `PhaseMargin`: the phase margin in degrees, `Inf` if the gain never crosses 0 dB.
- `PMFrequency`: the gain crossover frequency in rad/s, where the phase margin is read.
- `DelayMargin`: the extra time delay in seconds the loop tolerates before a gain crossover reaches -180 degrees: the phase margin there in radians divided by its frequency, the smallest over all the crossovers. A delay only adds phase lag, so when the phase margin is negative the delay that brings the next crossing is `(PM + 360)` degrees' worth. For a discrete loop it is in sample periods, as in MATLAB.
- `DMFrequency`: the gain crossover the delay margin belongs to. With several crossovers it can be another than `PMFrequency`.
- `Stable`: true when the loop closed with unit negative feedback is stable.

Evans adds four of its own:

- `GainMargin_dB` and `PhaseMargin_deg`: the same margins, with the units in the names.
- `ModulusMargin`: the smallest distance from the Nyquist curve to the point -1. MATLAB's `allmargin` does not report it.
- `MMFrequency`: the frequency at which that smallest distance occurs; 0 or `Inf` when it is an end of the curve.

A missing crossover gives `NaN` for its frequency.

Where MATLAB lists every crossover in a vector, Evans gives one value for each margin, the smallest. The result is an ordinary struct: `fieldnames(S)` lists the fields and `S.GainMargin` reads one.

## Example

```matlab
s = tf('s');
L = 4 / (s*(s + 1)*(s + 2));
S = allmargin(L);
fprintf('Pm = %.1f deg, Gm = %.2f dB\n', S.PhaseMargin_deg, S.GainMargin_dB)
fprintf('Delay margin: %.3f s\n', S.DelayMargin)
```

## See also

[margin](margin) · [nyquist](nyquist) · [bode](bode) · [feedback](feedback)
