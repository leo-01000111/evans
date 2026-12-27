# db

Level in decibels.

## Syntax

    y = db(x)
    y = db(x, 'power')

## Description

`db(x)` is `20*log10(abs(x))`, for an amplitude or a gain. `db(x, 'power')` is `10*log10(x)`.

## Example

```matlab
db([1 10 0.5])
```

## See also

[mag2db](mag2db) · [db2mag](db2mag) · [bode](bode)
