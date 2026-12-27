# db2mag

Decibels to gain.

## Syntax

    x = db2mag(y)

## Description

`db2mag(y)` is `10.^(y/20)`: 20 dB is a gain of 10, -6 dB about 0.5.

## Example

```matlab
db2mag([20 0 -6])
```

## See also

[mag2db](mag2db) · [db](db)
