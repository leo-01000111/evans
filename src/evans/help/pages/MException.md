# MException

An error as a value.

## Syntax

    err = MException(id, message, ...)

## Description

`id` has the form `'part:name'`; the message takes values as [sprintf](sprintf) does. [throw](throw) raises it, and `catch err` gives one with `err.identifier` and `err.message`.

## Example

```matlab
err = MException('lab:range', 'Gain %g is too high', 12);
try
    throw(err)
catch e
    disp(e.message)
end
```

## See also

[error](error) · [throw](throw) · [rethrow](rethrow)
