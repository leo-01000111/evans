# fileparts

Split a path into folder, name and extension.

## Syntax

    [folder, name, ext] = fileparts(file)

## Description

`ext` has its dot, and is only the last one: `b.tar.gz` gives the name `b.tar` and the extension `.gz`. With one output you get the folder.

## Example

```matlab
[folder, name, ext] = fileparts('data/step.csv')
```

## See also

[fullfile](fullfile) · [pwd](pwd) · [exist](exist)
