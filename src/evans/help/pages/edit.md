# edit

Open a script or function in the editor.

## Syntax

    edit name
    edit('name.m')

## Description

`edit` shows the file in the Console's editor. A file on the path is found by its name alone. The file must exist: `edit` does not make one.

## Example

```matlab
fid = fopen('hello.m', 'w');
fprintf(fid, 'disp(1)');
fclose(fid);
edit hello
```

## See also

[open](open) · [which](which)
