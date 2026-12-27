# Read the stability margins

How far a loop is from instability, in the window and at the prompt.

## What they say

The margins are read from the open loop `L`, everything the signal passes on one trip round the loop.

- The gain margin is how much larger the gain may become before the closed loop is unstable. In decibels, or as a plain factor.
- The phase margin is how much extra phase lag the loop can take at the frequency where the gain is 1. 45° to 60° is a usual aim: less and the step response rings.
- The delay margin is the phase margin turned into time: how much extra delay the loop can take.

## In the window

The bar at the bottom of Analyse shows whether the closed loop is stable, with its phase and gain margin. The Bode, Nyquist and Nichols panes mark the same points on the curves. A dash stands where a margin does not exist, for instance when the gain never reaches 1; hold the mouse over it for the reason.

A margin on its own does not prove stability: a loop that is already unstable can have a positive one. Look at the verdict first.

## At the prompt

[margin](margin) draws the Bode plot with the margins marked, or returns them as numbers; the gain margin is then a factor.

```matlab
L = 4/(s*(s + 1)*(s + 2));
[Gm, Pm, Wcg, Wcp] = margin(L);
fprintf('GM = %.1f dB, PM = %.1f deg\n', mag2db(Gm), Pm)
isstable(feedback(L, 1))
```

## See also

[margin](margin) · [allmargin](allmargin) · [bode](bode) · [nyquist](nyquist) · [isstable](isstable) · [mag2db](mag2db)
