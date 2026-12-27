# strcmpi

Whether two texts are the same, ignoring case.

## Syntax

    tf = strcmpi(s1, s2)

## Description

Like [strcmp](strcmp), but `'PID'` and `'pid'` count as equal.

## Example

```matlab
strcmpi('PID', 'pid')
```

## See also

[strcmp](strcmp) · [lower](lower)
