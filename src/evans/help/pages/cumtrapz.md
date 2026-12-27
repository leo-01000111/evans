# cumtrapz

Running integral of sampled data, by the trapezoidal rule.

## Syntax

    Q = cumtrapz(Y)
    Q = cumtrapz(X, Y)
    Q = cumtrapz(X, Y, dim)

## Description

`Q` has the size of `Y` and starts at 0; its last element is what [trapz](trapz) gives. Without `X` the samples are 1 apart. It turns a measured acceleration into a speed, for example.

## Example

```matlab
t = 0:0.1:1;
v = cumtrapz(t, 2*t);
v(end)
```

The integral of `2t` from 0 to 1 is 1.

## See also

[trapz](trapz) · [cumsum](cumsum) · [integral](integral)
