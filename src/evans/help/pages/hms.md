# hms

Hours, minutes and seconds.

## Syntax

    [h, m, s] = hms(t)

## Description

`hms(t)` takes a `datetime` or a `duration` and gives the three as numbers; the seconds keep their fraction.

## Example

```matlab
[h, m, s] = hms(duration(1, 2, 3.5))
```

## See also

[ymd](ymd) · [duration](duration) · [datetime](datetime)
