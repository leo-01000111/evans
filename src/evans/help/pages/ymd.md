# ymd

Year, month and day of a date.

## Syntax

    [y, m, d] = ymd(t)

## Description

`ymd(t)` gives the three as numbers, each the size of the `datetime` array `t`.

## Example

```matlab
[y, m, d] = ymd(datetime(2026, 1, 15))
```

## See also

[hms](hms) · [datetime](datetime)
