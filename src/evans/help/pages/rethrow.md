# rethrow

Raise a caught error again.

## Syntax

    rethrow(err)

## Description

Use it in a `catch` that deals with some errors and passes the others on.

## Example

```matlab
try
    try
        error('lab:stop', 'Stopped')
    catch e
        rethrow(e)
    end
catch e
    disp(e.message)
end
```

## See also

[throw](throw) · [MException](MException) · [error](error)
