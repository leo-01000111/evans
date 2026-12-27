# mag2db

Gain to decibels.

## Syntax

    y = mag2db(x)

## Description

`mag2db(x)` is `20*log10(x)`: a gain of 10 is 20 dB, a gain of 0.5 about -6 dB. Use it on the gain margin that [margin](margin) returns as a plain factor.

## Example

```matlab
[Gm, Pm] = margin(tf(4, [1 3 3 1]));
mag2db(Gm)
```

## See also

[db2mag](db2mag) · [db](db) · [margin](margin)
