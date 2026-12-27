# throw

Raise an error held in a variable.

## Syntax

    throw(err)

## Description

`err` is an [MException](MException).

## Example

```matlab
try
    throw(MException('lab:stop', 'Stopped'))
catch e
    disp(e.identifier)
end
```

## See also

[MException](MException) · [rethrow](rethrow) · [error](error)
