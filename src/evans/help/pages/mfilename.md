# mfilename

The name of the file that is running.

## Syntax

    name = mfilename
    name = mfilename('fullpath')
    name = mfilename('fullpathext')

## Description

Inside a script or function file, `mfilename` gives the file's name without the folder and without `.m`. `'fullpath'` gives the folder and the name, without `.m`; `'fullpathext'` keeps the `.m`. In a script opened in the editor and run from there, it gives that script's name; at the console it gives an empty text, as in MATLAB.

Limits of Evans:

- A script run from a string (a test, a live script cell) has no file, so `mfilename` gives an empty text.

## Example

```matlab
mfilename
```

At the console this prints an empty text.

## See also

[run](run) · [which](which) · [pwd](pwd)
