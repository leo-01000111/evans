# chirp

A sine whose frequency changes.

## Syntax

    y = chirp(t, f0, t1, f1)
    y = chirp(..., method)

## Description

The frequency is `f0` at 0 and `f1` at `t1`, in hertz. `method` is `'linear'`, `'quadratic'` or `'logarithmic'`.

## Example

```matlab
t = 0:0.01:1;
y = chirp(t, 1, 1, 10);
plot(t, y)
```

## See also

[square](square)
