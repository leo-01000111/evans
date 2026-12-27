# replaceBetween

Replace the text between two marks.

## Syntax

    s = replaceBetween(str, first, last, new)

## Description

What stands between `first` and `last` becomes `new`; the marks stay.

## Example

```matlab
replaceBetween('gain [old]', '[', ']', 'new')
```

## See also

[eraseBetween](eraseBetween) · [extractBetween](extractBetween) · [strrep](strrep)
