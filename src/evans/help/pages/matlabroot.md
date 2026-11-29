# matlabroot

Evans' own install folder.

## Syntax

    folder = matlabroot

## Description

There is no MATLAB inside Evans, so `matlabroot` returns the folder Evans itself is installed in (the folder of its `evans` package), the closest thing to MATLAB's root folder. Scripts that build file names from it find their way to Evans' files, not to a MATLAB installation. Which folder it is depends on the machine.

## Example

```matlab
isfolder(matlabroot)
```

Prints 1.

## See also

[version](version) · [pwd](pwd) · `fullfile`
