# clock

The current date and time as a vector.

## Syntax

    c = clock

## Description

A row `[year month day hour minute seconds]`, with fractional seconds. New code can use `datetime` instead.

## Example

```matlab
c = clock;
c(1)
```

## See also

[now](now) · [datestr](datestr) · [datevec](datevec)
