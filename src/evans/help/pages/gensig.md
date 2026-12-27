# gensig

A periodic test signal for lsim: a sine, a square wave or pulses.

## Syntax

    [u, t] = gensig(type, tau)
    [u, t] = gensig(type, tau, Tf)
    [u, t] = gensig(type, tau, Tf, Ts)

## Description

`type` is `'sine'`, `'square'` or `'pulse'`, and `tau` is the period in seconds. The signal lasts `Tf` seconds with a sample every `Ts`; without them, five periods with 64 samples each. Both outputs are columns, ready for [lsim](lsim).

All three have amplitude 1 and start at 0, except the pulses. The square wave goes between 0 and 1, low in the first half of each period: `2*u - 1` makes it swing between -1 and 1. The pulse is 1 for a single sample at the start of each period.

## Example

```matlab
G = tf(2, [1 1 2]);
[u, t] = gensig('square', 10, 30, 0.05);
lsim(G, u, t)
```

## See also

[lsim](lsim) · [step](step) · [square](square)
