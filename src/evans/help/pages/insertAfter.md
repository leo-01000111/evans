# insertAfter

Put text in after a piece of text.

## Syntax

    s = insertAfter(str, pat, new)
    s = insertAfter(str, pos, new)

## Description

`new` goes in after every place where `pat` is found, or after character number `pos`.

## Example

```matlab
insertAfter('step response', 'step', ' and impulse')
```

## See also

[insertBefore](insertBefore) · [strrep](strrep) · [replaceBetween](replaceBetween)
