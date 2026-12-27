# strcmp

Whether two texts are the same.

## Syntax

    tf = strcmp(s1, s2)

## Description

Compare text with `strcmp`, not with `==`: `'abc' == 'abcd'` is an error, as the lengths differ. Upper and lower case count; [strcmpi](strcmpi) ignores them. With a cell array there is one answer for each cell.

## Example

```matlab
strcmp('PID', 'pid')
strcmp({'P', 'PI', 'PID'}, 'PI')
```

## See also

[strcmpi](strcmpi) · [contains](contains) · [isequal](isequal)
