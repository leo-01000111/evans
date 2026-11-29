# fread

Read binary data from an open file.

## Syntax

    A = fread(fid)
    A = fread(fid, sizeA)
    A = fread(fid, sizeA, precision)
    A = fread(fid, sizeA, precision, 0, machinefmt)
    [A, count] = fread(...)

## Description

`fread` reads bytes as unsigned 8-bit integers by default, or values of `precision`: `'int16'`, `'uint32'`, `'single'`, `'double'`, `'char'` and the rest. `sizeA` is a count, `Inf` for everything to the end of the file, or `[m n]`; the values come back in a column, or shaped as in [fscanf](fscanf). `machinefmt` is `'ieee-le'` or `'ieee-be'`, else the file's own from [fopen](fopen).

The class of the result follows MATLAB. A plain `'int16'` gives doubles. `'*int16'` (or `'int16=>int16'`) keeps the stored class, so `fread(fid, Inf, '*uint8')` is a `uint8` column; `'uint8=>char'` and `'*char'` give text; `'int16=>int32'` and the like convert to the class after the arrow.

Evans does not support a non-zero skip value.

## Example

```matlab
fid = fopen('b.bin', 'w'); fwrite(fid, [1 -2 300], 'int16'); fclose(fid);
fid = fopen('b.bin');
A = fread(fid, Inf, 'int16')
fclose(fid);
```

## See also

[fwrite](fwrite) · [fopen](fopen) · [fseek](fseek)
