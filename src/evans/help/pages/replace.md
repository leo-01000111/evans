# replace

Replace text by other text.

## Syntax

    s = replace(str, old, new)

## Description

`old` and `new` are texts, or lists of the same length. Unlike `regexprep`, nothing in them has a special meaning.

## Example

```matlab
s = replace("a-b-c", "-", "+")
```

## See also

[strrep](strrep) · [regexprep](regexprep) · [erase](erase)
