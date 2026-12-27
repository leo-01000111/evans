# bodemag

The magnitude half of a Bode diagram.

## Syntax

    bodemag(sys)
    bodemag(sys, w)
    bodemag(sys, {wmin, wmax})
    bodemag(sys1, sys2, ...)

## Description

`bodemag` draws the gain in dB against frequency and leaves the phase out, which suits a filter, or a sensitivity function set against its limit. Models and frequencies are given as to [bode](bode).

It only draws. For the numbers use `[mag, phase, w] = bode(sys)`.

## Example

```matlab
L = tf(10, [1 3 2 0]);
S = feedback(1, L);
T = feedback(L, 1);
bodemag(S, T)
legend('S', 'T')
```

## See also

[bode](bode) · [sigma](sigma) · [margin](margin) · [loglog](loglog)
