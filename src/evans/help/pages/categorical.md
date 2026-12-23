# categorical

An array of values out of a fixed list of names.

## Syntax

    c = categorical(A)
    c = categorical(A, values, names)
    c = categorical(..., 'Ordinal', true)

## Description

`A` is text, numbers or logicals. Without a list the categories are the values found, sorted. Compare with `==` and a text; an ordinal array also takes `<` and `>`. `bar` and `histogram` label their axis with the names.

## Example

```matlab
c = categorical(["red" "blue" "red"]);
n = countcats(c)
c == "red"
```

## See also

[categories](categories) · [countcats](countcats)
