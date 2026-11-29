# tempname

A name for a temporary file.

## Syntax

    name = tempname
    name = tempname(folder)

## Description

`tempname` returns a full file name in [tempdir](tempdir) (or in `folder`) that is unlikely to exist: a fresh random name starting with `tp`. It only makes up the name; no file is created, so create it yourself and [delete](delete) it when done.

## Example

```matlab
name = tempname;
exist(name, 'file')
```

Prints 0.

## See also

[tempdir](tempdir) · `fullfile` · [delete](delete)
