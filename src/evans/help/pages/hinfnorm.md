# hinfnorm

The largest gain of a model over all frequencies.

## Syntax

    g = hinfnorm(sys)

## Description

It is `norm(sys, Inf)`: the peak of the Bode magnitude, or of the largest singular value for several inputs and outputs. An unstable model gives `Inf`.

## Example

```matlab
G = tf(1, [1 0.2 1]);
hinfnorm(G)
mag2db(hinfnorm(G))
```

## See also

[getPeakGain](getPeakGain) · [norm](norm) · [bode](bode)
