# struct

A structure: named fields under one variable.

## Syntax

    s = struct('name', value, ...)
    s = struct

## Description

Fields can also simply be assigned: `s.mass = 2`. Read them back as `s.mass`, or with a name in a variable as `s.(name)`. A cell array as a value makes an array of structures, one for each cell; to store the cell itself, put it in another pair of braces.

## Example

```matlab
motor = struct('R', 1, 'L', 0.5, 'Kt', 0.01);
motor.J = 0.02;
motor
```

## See also

[fieldnames](fieldnames) · [isfield](isfield) · [rmfield](rmfield) · [struct2table](struct2table)
