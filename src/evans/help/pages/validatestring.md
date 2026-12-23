# validatestring

The full word a short form stands for.

## Syntax

    s = validatestring(str, choices)

## Description

Letter case does not matter. Text that begins none of the choices, or several, is an error.

## Example

```matlab
s = validatestring('app', {'apple', 'pear'})
```

## See also

[startsWith](startsWith)
