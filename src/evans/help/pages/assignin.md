# assignin

Set a variable in another workspace.

## Syntax

    assignin('base', name, value)
    assignin('caller', name, value)

## Description

`assignin('base', 'x', 5)` sets the variable `x` in the base workspace (the one the console shows), also when it is called from inside a function. The name must be a valid variable name.

Limits of Evans:

- `'caller'` works where the caller is the console or a script, where it is the same workspace as `'base'`. From inside a function it stops with an error that says so: Evans cannot write into another function's variables. Return the value from the function instead.
- Any other workspace name stops with an error.

## Example

```matlab
assignin('base', 'fresh', 12);
fresh
```

Prints `fresh = 12`.

## See also

[evalin](evalin) · [eval](eval) · [exist](exist)
