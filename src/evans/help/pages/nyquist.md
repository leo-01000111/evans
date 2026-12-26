# nyquist

Nyquist diagram of an open-loop transfer function, with the critical point -1 and the encirclement count that decides closed-loop stability.

## Syntax

    nyquist(sys)
    nyquist(sys, w)
    nyquist(sys, {wmin, wmax})
    nyquist(sys1, sys2, ...)
    [re, im, w] = nyquist(sys, ...)

## Description

`nyquist(sys)` plots `L(jω)` in the complex plane for a `tf`, `zpk` or `ss` model: the solid curve for positive frequencies, its mirror image for negative frequencies dashed. The point -1 is marked, and a dashed unit circle helps read gain crossover.

The title states the Nyquist count for closing the loop with unity negative feedback: `N` clockwise encirclements of -1 by the full contour, `P` open-loop poles in the right half-plane, and `Z = N + P` closed-loop poles in the right half-plane, with the verdict on closed-loop stability. The contour passes to the right of open-loop poles on the imaginary axis (integrators), so those are not counted in `P`. The counts come from the poles and zeros themselves, not from the drawn curve, so they do not depend on the frequency range. Pass the loop transfer function `L = C*G`, and the count describes closing that loop.

`nyquist(sys, w)` evaluates the response at the frequencies in `w` (rad/s), and `nyquist(sys, {wmin, wmax})` at 500 logarithmically spaced points between the limits. `nyquist(sys1, sys2, ...)` overlays several systems.

`grid on` after the plot replaces the rectangular grid with M-circles, as in MATLAB: the loci of constant closed-loop gain `|L/(1+L)|`, labelled in dB, with 0 dB the vertical line Re = -1/2. The circle with the highest gain that the curve touches gives the resonant peak of the closed loop. Above 0 dB a higher gain is a smaller circle, closer round -1.

With output arguments nothing is drawn. `re` and `im` are the real and imaginary parts of the response for positive frequencies and `w` the frequencies. `re` and `im` are 1-by-1-by-N for a single-input, single-output model, as in MATLAB; `squeeze` them for vectors. Plot options from [nyquistoptions](nyquistoptions) are accepted: `Grid` set to `'on'` draws the M-circles, and the other options are ignored for now. A MIMO model with outputs gives `ny`-by-`nu`-by-N arrays, one per input/output pair; plotting a MIMO model is not supported yet and stops with an error.

## Example

```matlab
L = tf(4, [1 3 3 1]);
nyquist(L); grid on
[re, im, w] = nyquist(L, {0.01, 100});
k = find(im(1:end-1) .* im(2:end) < 0, 1);
fprintf('Crosses the real axis at %.3f (w = %.3f rad/s)\n', re(k), w(k))
```

## See also

[bode](bode) · [margin](margin) · [nichols](nichols) · [feedback](feedback) · [nyquistoptions](nyquistoptions)
