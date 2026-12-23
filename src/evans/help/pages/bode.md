# bode

Bode diagram of a dynamic system: gain in dB and phase in degrees against frequency on a logarithmic axis.

## Syntax

    bode(sys)
    bode(sys, w)
    bode(sys, {wmin, wmax})
    bode(sys1, sys2, ...)
    bode(sys, opts)
    mag = bode(sys)
    [mag, phase, w] = bode(sys, ...)

## Description

`bode(sys)` plots the frequency response of `sys`, a `tf`, `zpk` or `ss` model, as two panels: magnitude in dB and phase in degrees, both against angular frequency in rad/s. The frequency range is chosen from the poles and zeros and reaches past the crossover of a high-gain loop; extra points are placed at lightly damped poles and zeros, so sharp resonances and notches are not stepped over. For a discrete model it ends at the Nyquist frequency `pi/Ts`, as in MATLAB: above it the response of a sampled system only repeats. No margin markers are drawn; use [margin](margin) for those.

`bode(sys, w)` evaluates the response at the frequencies in the vector `w` (rad/s). `bode(sys, {wmin, wmax})` uses 500 logarithmically spaced points between the two limits.

`bode(sys1, sys2, ...)` draws every system on the same axes, over one frequency range covering all of them. Each curve is labelled with the name of its variable.

`bode(sys, opts)` applies options made with [bodeoptions](bodeoptions). Evans uses the title, the axis limits (`XLim`, `YLim`) and phase matching (`PhaseMatching`, `PhaseMatchingFreq`, `PhaseMatchingValue`). The unit options (`FreqUnits`, `MagUnits`) are accepted and have no effect yet.

With output arguments nothing is drawn. `mag` is the gain as an absolute ratio (not in dB) and `phase` is in degrees, each 1-by-1-by-N for a single-input, single-output model, as in MATLAB: `squeeze(mag)` gives the vector, and `mag(:)` does too. `w` is in rad/s. A scalar `w` is one frequency. Convert the gain with `20*log10(mag)` to compare with the plot. Ask for outputs one system at a time. A MIMO model gives `ny`-by-`nu`-by-N arrays, one response per input/output pair, all on one frequency grid; plotting a MIMO model is not supported yet and stops with an error.

## Example

```matlab
G = tf(10, [1 2 10]);
bode(G)
[mag, phase] = bode(G, [1 3.16 10]);
disp(20*log10(mag))
disp(phase)
```

## See also

[margin](margin) · [nyquist](nyquist) · [nichols](nichols) · [bandwidth](bandwidth) · [bodeoptions](bodeoptions) · [freqresp](freqresp)
