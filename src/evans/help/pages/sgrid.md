# sgrid

Lines of constant damping and constant natural frequency on a root locus or pole-zero map.

## Syntax

    sgrid
    sgrid(z, wn)
    sgrid('new')

## Description

`sgrid` draws the grid on the current axes: straight lines from the origin where the damping ratio is constant (0.1 to 0.9) and half circles where the natural frequency is constant, in rad/s. A pole on the 0.5 line has a damping ratio of 0.5, whatever the gain that put it there, so the gain to choose is the one where the locus crosses the line you want.

`sgrid(z, wn)` draws only the damping ratios in `z` and the frequencies in `wn`; give `[]` for none. `sgrid('new')` starts empty axes with the grid and holds them for the plot that follows.

`grid on` does the same as `sgrid` on a [rlocus](rlocus) or [pzmap](pzmap) of a continuous system.

## Example

```matlab
G = tf(1, [1 3 2 0]);
rlocus(G)
sgrid(0.5, [])
```

The locus crosses the line of damping 0.5 near `-0.33 + 0.58i`.

## See also

[zgrid](zgrid) · [rlocus](rlocus) · [pzmap](pzmap) · [grid](grid) · [damp](damp)
