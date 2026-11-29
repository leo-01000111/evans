# tempdir

The folder for temporary files.

## Syntax

    folder = tempdir

## Description

`tempdir` returns the full path of the system's folder for temporary files, ending with the file separator ([filesep](filesep)). Which folder it is depends on the machine.

## Example

```matlab
folder = tempdir;
isfolder(folder)
```

Prints 1.

## See also

[tempname](tempname) · [pwd](pwd) · `fullfile`
