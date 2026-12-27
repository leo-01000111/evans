# eraseBetween

Remove the text between two marks.

## Syntax

    s = eraseBetween(str, first, last)

## Description

What stands between `first` and `last` goes; the marks stay.

## Example

```matlab
eraseBetween('gain [old]', '[', ']')
```

## See also

[replaceBetween](replaceBetween) · [extractBetween](extractBetween) · [strrep](strrep)
