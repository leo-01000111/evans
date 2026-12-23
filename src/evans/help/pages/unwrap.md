# unwrap

Remove the jumps of 2*pi from a phase.

## Syntax

    q = unwrap(p)

## Description

A jump of pi or more between two samples is taken as a wrap.

## Example

```matlab
q = unwrap([0 3 6 9] - 2*pi*[0 0 1 1])
```

## See also

[bode](bode)
