# d2d

Give a sampled model another sample time.

## Syntax

    sys2 = d2d(sys, Ts)
    sys2 = d2d(sys, Ts, method)

## Description

The model is taken back to continuous time and sampled again with `Ts`, by default holding the input between samples (`'zoh'`). `method` is one that both [d2c](d2c) and [c2d](c2d) know, such as `'tustin'`.

## Example

```matlab
H = c2d(tf(1, [1 1]), 0.1);
H2 = d2d(H, 0.5)
```

## See also

[c2d](c2d) · [d2c](d2c)
