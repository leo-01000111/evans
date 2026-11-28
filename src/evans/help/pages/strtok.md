# strtok

The first token of a text, and what follows it.

## Syntax

    token = strtok(str)
    token = strtok(str, delimiters)
    [token, remain] = strtok(...)

## Description

`strtok(str)` skips any leading white space and returns the text up to the next white space. `remain` is the rest, starting with the delimiter that ended the token. `strtok(str, delimiters)` uses each character of `delimiters` as a delimiter instead. A cell array of character vectors gives cells of tokens and remainders.

## Example

```matlab
[tok, rest] = strtok('hello world')
strtok('a,b,c', ',')
```

## See also

[strsplit](strsplit) · [split](split) · [strtrim](strtrim)
