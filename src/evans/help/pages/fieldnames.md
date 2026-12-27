# fieldnames

The names of a structure's fields.

## Syntax

    names = fieldnames(s)

## Description

A column cell array of text, in the order the fields were added. It is the usual way to go through all of them.

## Example

```matlab
s.a = 1;  s.b = 2;
names = fieldnames(s);
for k = 1:numel(names)
    fprintf('%s = %g\n', names{k}, s.(names{k}))
end
```

## See also

[struct](struct) · [isfield](isfield) · [getfield](getfield)
