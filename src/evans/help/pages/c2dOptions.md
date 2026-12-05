# c2dOptions

Options for `c2d`.

## Syntax

    opts = c2dOptions
    opts = c2dOptions('Method', 'tustin', 'PrewarpFrequency', wp)

## Description

`c2dOptions` returns a struct with the fields `Method` (default `'zoh'`), `PrewarpFrequency` (rad/s, `0` for none), `FractDelayApproximationOrder` and `TolIntegral`. Pass it to `c2d` in place of the method: `c2d(sys, Ts, opts)`.

A `PrewarpFrequency` needs `Method` `'tustin'`. The methods `'impulse'` and `'least-squares'` are not supported by `c2d` in Evans, and the delay and tolerance fields are kept but not used.

## Example

```matlab
G = tf(1, [1 1]);
opts = c2dOptions('Method', 'tustin', 'PrewarpFrequency', 5);
Gd = c2d(G, 0.1, opts)
```

## See also

[c2d](c2d) · [d2c](d2c)
