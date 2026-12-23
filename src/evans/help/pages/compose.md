# compose

Format numbers into an array of texts.

## Syntax

    s = compose(fmt, A)

## Description

One text for each row of `A`. `fmt` is written as for `sprintf`; a string gives a string array and a char vector a cell array.

## Example

```matlab
s = compose("x = %d", [1; 2; 3])
```

## See also

[sprintf](sprintf)
