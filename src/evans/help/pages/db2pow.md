# db2pow

From decibels to a ratio of powers.

## Syntax

    y = db2pow(x)

## Description

`db2pow(x)` is `10^(x/10)`: 3 dB is close to a factor of 2. Use it for powers and power spectra; the gain of a system is an amplitude, which [db2mag](db2mag) converts, with 20 in place of 10.

## Example

```matlab
db2pow([0 3 10 20])
```

## See also

[pow2db](pow2db) · [db2mag](db2mag) · [mag2db](mag2db) · [db](db)
