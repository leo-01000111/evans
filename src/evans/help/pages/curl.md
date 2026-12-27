# curl

The curl of a vector field.

## Syntax

    c = curl(F, [x y z])

## Description

`F` holds the three components of a symbolic field; the answer is a column of three.

## Example

```matlab
syms x y z
curl([-y x 0], [x y z])
```

## See also

[divergence](divergence) · [gradient](gradient) · [laplacian](laplacian)
