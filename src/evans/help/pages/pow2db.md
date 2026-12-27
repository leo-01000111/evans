# pow2db

From a ratio of powers to decibels.

## Syntax

    x = pow2db(y)

## Description

`pow2db(y)` is `10*log10(y)`. A power of 0 gives `-Inf`, and a negative one is an error. The gain of a system is an amplitude: use [mag2db](mag2db) for it.

## Example

```matlab
pow2db([1 2 10 100])
```

## See also

[db2pow](db2pow) · [mag2db](mag2db) · [db2mag](db2mag) · [db](db)
