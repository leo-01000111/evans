# help

List the console's commands, or show one command's syntax.

## Syntax

    help
    help name

## Description

`help` with no argument prints the console's commands, grouped. `help name` prints the summary and the syntax lines of the command's help page; the full page is in Help > Command reference.

`help name` of a function file of your own (in the current folder or on the path) prints the file's first comment block, the lines of `%` comments at the top. A file with no comments prints `No help found for name.`

`help_fm` is an old name for `help` and still works, so scripts written with it run.

## Example

```matlab
help
help step
```

## See also

[who](who) · [which](which)
