# extractAfter

The text after a mark.

## Syntax

    s = extractAfter(str, mark)

## Description

`mark` is some text, or the position of a character. When the text is not there the answer is `<missing>` for a string and empty for a char vector.

## Example

```matlab
s = extractAfter("key=value", "=")
```

## See also

[extractBefore](extractBefore) · [extractBetween](extractBetween)
