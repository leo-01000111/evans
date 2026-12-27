# zgrid

Lines of constant damping and constant natural frequency for a sampled system, on the z-plane.

## Syntax

    zgrid
    zgrid(z, wn)
    zgrid(z, wn, T)
    zgrid('new')

## Description

`zgrid` draws the same two families of lines as [sgrid](sgrid), carried over to the z-plane by `z = e^(sT)`: spirals of constant damping ratio, and curves of constant natural frequency labelled as fractions of `π/T`. The unit circle, inside which a sampled system is stable, is drawn too.

`zgrid(z, wn)` draws only the damping ratios and frequencies given, with `wn` in radians per sample. With the sample time `T` as well, `wn` is in rad/s. `grid on` does the same as `zgrid` on a [rlocus](rlocus) or [pzmap](pzmap) of a sampled system.

## Example

```matlab
G = c2d(tf(1, [1 1 0]), 0.2);
rlocus(G)
zgrid
```

## See also

[sgrid](sgrid) · [rlocus](rlocus) · [pzmap](pzmap) · [c2d](c2d)
