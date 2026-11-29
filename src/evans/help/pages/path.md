# path

Show or set the search path.

## Syntax

    path
    p = path
    path(newpath)
    path(path1, path2)

## Description

`path` lists the folders added with [addpath](addpath), first one searched first. `p = path` returns them as one text joined by [pathsep](pathsep). `path(newpath)` replaces the path by the folders in `newpath` (a text joined by `pathsep`); `path(path1, path2)` sets it to the two joined. `path(p)` with a `p` saved earlier therefore restores the path, and `path(newfolder, path)` adds a folder to the front. Folders that do not exist are dropped.

Limits of Evans:

- The path holds only what `addpath` or `path` put there. MATLAB's own folders do not appear, and the current folder, which is always searched first, is not listed.

## Example

```matlab
p0 = path;
addpath(pwd);
numel(path) > numel(p0)
path(p0);
isequal(path, p0)
```

Both lines print 1.

## See also

[addpath](addpath) · [genpath](genpath) · [pathsep](pathsep) · [cd](cd)
