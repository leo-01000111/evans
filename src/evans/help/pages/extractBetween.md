# extractBetween

The text between two marks.

## Syntax

    s = extractBetween(str, first, last)
    s = extractBetween(..., 'Boundaries', 'inclusive')

## Description

Every such stretch is returned, one to a row.

## Example

```matlab
s = extractBetween("<a><b>", "<", ">")
```

## See also

[extractAfter](extractAfter) · [extractBefore](extractBefore)
