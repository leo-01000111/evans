# warning

Show a warning and carry on.

## Syntax

    warning('message')
    warning('format', a1, a2, ...)
    warning('off', id)

## Description

The message is printed and the script goes on. `warning('off', id)` silences the warnings with that identifier, and `warning('off', 'all')` all of them; `'on'` brings them back. [lastwarn](lastwarn) returns the last message.

## Example

```matlab
warning('The gain %g is high.', 40)
lastwarn
```

## See also

[error](error) · [lastwarn](lastwarn)
