# getPeakGain

The largest gain of a system over all frequencies.

## Syntax

    gpeak = getPeakGain(sys)
    [gpeak, fpeak] = getPeakGain(sys)

## Description

`gpeak` is the highest value of the Bode magnitude, as a plain factor, and `fpeak` the frequency in rad/s where it occurs. For the sensitivity `S = feedback(1, L)` it measures how robust the loop is: a peak below 2 is a common target. An unstable system gives `Inf`.

## Example

```matlab
L = tf(1, [1 1 0]);
[Ms, w] = getPeakGain(feedback(1, L))
```

## See also

[bode](bode) · [norm](norm) · [bandwidth](bandwidth) · [margin](margin)
