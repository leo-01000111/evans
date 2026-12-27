# polyvalm

A polynomial of a matrix.

## Syntax

    Y = polyvalm(p, A)

## Description

`polyvalm(p, A)` puts the square matrix `A` into the polynomial `p`, with matrix powers and the constant term times the identity. [polyval](polyval) works element by element instead. A matrix put into its own characteristic polynomial gives zero.

## Example

```matlab
A = [1 2; 3 4];
polyvalm(poly(A), A)
```

## See also

[polyval](polyval) · [poly](poly) · [charpoly](charpoly)
