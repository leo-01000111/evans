# rlocfind

The gain that puts a closed-loop pole at a chosen point.

## Syntax

    k = rlocfind(sys, p)
    [k, poles] = rlocfind(sys, p)

## Description

`k` is the gain for which a pole of the loop is closest to `p`, by the magnitude condition `k = 1/|G(p)|`. If `p` lies on the root locus, a pole lands on it exactly. `poles` lists all the closed-loop poles at that gain, one column for each point in `p`.

Without a point the command waits for a click on the plot, which Evans does not do; on Analyse you can drag a pole along the root locus instead.

## Example

```matlab
G = tf(1, [1 2 0]);
[k, poles] = rlocfind(G, -1+2i)
```

## See also

[rlocus](rlocus) · [feedback](feedback) · [pole](pole) · [damp](damp)
