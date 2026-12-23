# save

Save workspace variables to a file.

## Syntax

    save filename
    save filename var1 var2 ...
    save(filename, 'var1', 'var2', ...)
    save filename -append
    save filename -v7.3
    save filename var -ascii
    save(filename, '-struct', 's')

## Description

`save` writes workspace variables to `filename`, resolved from the folder of the running script (the current folder at the prompt). With no variable names it saves them all; with names, only those. A name may contain the wildcards `*`, `?` and `[...]`, so `save('d.mat', 'a*')` saves every variable that starts with `a`. A name with no wildcard that is not a variable stops with "Variable 'x' not found." The default file name is `matlab.mat`, and `.mat` is added to a name with no extension.

The default is a version 5 MAT-file. `-v7.3` writes an HDF5 MAT-file instead, and `-append` adds variables to an existing file, replacing those with the same name and keeping the others. It stops with an error when the file holds something Evans cannot read (a table, for example), since that would be lost. Variables can be numbers (with their class: double, single, integer or logical), complex numbers, character arrays, cells, structs and struct arrays, with their shapes, empty ones included.

`save(filename, '-struct', 's')` saves the fields of the scalar struct `s` as separate variables (`save(filename, '-struct', 's', 'a*')` only the fields that match); a name that is not a scalar struct stops with "The argument to -struct must be the name of a scalar structure variable." Complex values keep their imaginary parts through `save` and `load`.

`-ascii` writes the numeric variables as plain text, eight significant digits in exponent form, with the variables stacked as rows. No `.mat` is added then, and `load` reads such a file back as a matrix.

Limits: function handles, tables, systems and other objects cannot be saved. When `save` has no variable list, or a list of several names or a wildcard, it saves every variable it can and prints one warning for each it skipped, as in "Warning: Variable 'f' of class 'function_handle' was not saved: Evans cannot write a value of this class to a MAT-file." When the one variable you asked for by name is unsavable, `save` stops with "Cannot save variable 'f': Evans cannot write a value of class 'function_handle' to a MAT-file." A string in double quotes is saved as a character vector, so it loads back as `char`, and a string array such as `["a" "b"]` as a cell of character vectors. In a file saved by an older Evans, whole numbers may load as `int64` and cells as one row: save them again from the script that made them.

## Example

```matlab
a = [1 2; 3 4];
name = 'run 7';
save('evans_demo.mat', 'a', 'name');
clear a name
S = load('evans_demo.mat');
size(S.a)
S.name
delete('evans_demo.mat');
```

The file is read back as the struct `S`, whose field `a` is 2 by 2 and whose field `name` is `run 7`; the last line removes the file.

## See also

[load](load) · [who](who) · [clear](clear) · [delete](delete)
