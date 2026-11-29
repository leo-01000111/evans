# genpath

A folder and all its subfolders, as one path text.

## Syntax

    p = genpath(folder)
    p = genpath(folder, exclude)

## Description

`genpath(folder)` returns the full path of `folder` followed by every folder below it, each followed by the path separator ([pathsep](pathsep)), in a single row of text. It is meant for `addpath(genpath(folder))`, which puts a whole tree on the path. As in MATLAB, folders whose names start with `@` (class folders), `+` (packages) or `.`, and folders called `private`, are left out together with everything below them.

`exclude` is a name, or several joined by the path separator, of further folder names to leave out. A folder that does not exist gives an empty text.

## Example

```matlab
p = genpath(pwd);
ischar(p) && endsWith(p, pathsep)
```

Prints 1.

## See also

[addpath](addpath) · [path](path) · [pathsep](pathsep) · [cd](cd)
