# insertBefore

Put text in before a piece of text.

## Syntax

    s = insertBefore(str, pat, new)
    s = insertBefore(str, pos, new)

## Description

`new` goes in before every place where `pat` is found, or before character number `pos`.

## Example

```matlab
insertBefore('plot.png', '.', '_final')
```

## See also

[insertAfter](insertAfter) · [strrep](strrep) · [replaceBetween](replaceBetween)
