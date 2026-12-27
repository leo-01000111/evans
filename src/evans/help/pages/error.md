# error

Stop with an error message.

## Syntax

    error('message')
    error('format', a1, a2, ...)
    error('part:part', 'format', a1, ...)

## Description

The script or function stops and the message is shown in red. The format is that of [sprintf](sprintf). A first argument like `'lab:badGain'`, followed by a message, is an identifier that a `catch` can look at. Inside `try ... catch err ... end` the message is `err.message`.

## Example

```matlab
try
    K = -1;
    if K < 0
        error('The gain must be positive, not %g.', K)
    end
catch err
    disp(err.message)
end
```

## See also

[warning](warning) · [getReport](getReport) · [lastwarn](lastwarn) · [sprintf](sprintf)
