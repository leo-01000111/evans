# getReport

The report of a caught error.

## Syntax

    r = getReport(err)
    r = err.getReport()

## Description

`err` is the error a `catch err` block caught. The report is a text that starts with `Error:` and holds the error's message.

Limits of Evans:

- Only the basic form exists. MATLAB's report also lists the call stack; Evans keeps none, so the report is `Error: ` and the message. Options given after `err` (`'basic'`, `'extended'`) are accepted and make no difference.

## Example

```matlab
try
    error('demo:bad', 'value %d is bad', 3);
catch err
    r = getReport(err)
end
```

Prints `r = 'Error: value 3 is bad'`.

## See also

[lastwarn](lastwarn) · `error` · `try`
