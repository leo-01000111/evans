# lastwarn

The last warning that was issued.

## Syntax

    msg = lastwarn
    [msg, id] = lastwarn
    lastwarn(msg)
    lastwarn(msg, id)

## Description

`lastwarn` returns the text of the last warning raised with `warning(...)` and, as a second output, its identifier (empty when it had none). Both are empty until a warning is raised. `lastwarn(msg)` and `lastwarn(msg, id)` set them by hand; `lastwarn('')` clears them, the usual way to check whether a call warns:

```
lastwarn('');
result = somefunction(x);
if ~isempty(lastwarn), disp('it warned'); end
```

Limits of Evans:

- Only warnings raised by your own `warning(...)` calls are remembered; the warnings Evans prints from inside its own functions are not.

## Example

```matlab
lastwarn('');
warning('demo:id', 'value %d is large', 7);
[msg, id] = lastwarn
```

Prints `msg = 'value 7 is large'` and `id = 'demo:id'`.

## See also

[getReport](getReport) · `error` · `try`
