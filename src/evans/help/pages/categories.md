# categories

The names of the categories of an array.

## Syntax

    names = categories(c)

## Description

A column cell array, in the order of the categories. `addcats`, `removecats`, `renamecats`, `mergecats` and `reordercats` change them.

## Example

```matlab
names = categories(categorical({'b', 'a', 'b'}))
```

## See also

[categorical](categorical) · [countcats](countcats)
