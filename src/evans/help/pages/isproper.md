# isproper

Whether a transfer function has no more zeros than poles.

## Syntax

    b = isproper(sys)

## Description

An improper transfer function, such as a pure derivative, cannot be simulated or written as a state-space model.

## Example

```matlab
isproper(tf(1, [1 1]))
isproper(tf([1 0], 1))
```

## See also

[tf](tf) · [pole](pole) · [zero](zero)
