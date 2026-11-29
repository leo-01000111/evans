# run

Run a script file.

## Syntax

    run('file.m')
    run('folder/file')
    run file

## Description

`run` runs the script `file.m` in the workspace, as if its lines had been typed there. The name may have the `.m` or not, may be written with folders (`run('sub/x.m')`), and may contain dots (`run('C.3.2.m')` runs the file `C.3.2.m`). A name without folders is looked for in the current folder and then on the path (see [addpath](addpath)).

As in MATLAB, `run` makes the script's own folder the current folder while the script runs, so the script finds its data files beside it, and puts the old current folder back afterwards, also when the script stops with an error.

A name that is not found stops with "Unable to find file or directory 'name'."

Limits of Evans:

- The script always runs in the base workspace, also when `run` is called inside a function.
- `run` returns nothing.

## Example

```matlab
fid = fopen('demo_run.m', 'w'); fprintf(fid, 'answer = 6 * 7;\n'); fclose(fid);
run('demo_run.m')
answer
delete('demo_run.m')
```

Prints `answer = 42`.

## See also

[addpath](addpath) · [cd](cd) · [eval](eval) · [mfilename](mfilename)
