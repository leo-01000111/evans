# sigma

Singular values of the frequency response: the largest and smallest gains of a model with several inputs and outputs.

## Syntax

    sigma(sys)
    sigma(sys, w)
    sigma(sys, w, type)
    sigma(sys1, sys2, ...)
    [sv, w] = sigma(sys)

## Description

A model with several inputs has no single gain at a frequency: it depends on how the inputs are mixed. The singular values bound it. The first curve is the largest gain any mix can get and the last one the smallest. With one input and one output there is one curve, the magnitude of [bode](bode).

`sv` has one row for each singular value, largest first, and one column for each frequency in the column `w`. They are plain factors; the plot is in dB.

For a model with as many inputs as outputs, `type` 1 takes the inverse of the response `H`, 2 takes `I + H` and 3 takes `I + inv(H)`.

## Example

```matlab
G = ss([-1 2; 0 -3], eye(2), [1 0; 1 1], zeros(2));
sigma(G)
peak = max(max(sigma(G)))
```

## See also

[bode](bode) · [bodemag](bodemag) · [getPeakGain](getPeakGain) · [svd](svd)
