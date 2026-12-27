# hadamard

A matrix of ones and minus ones with orthogonal columns.

## Syntax

    H = hadamard(n)

## Description

`H'*H` is `n` times the identity. `n` must be a power of two.

## Example

```matlab
H = hadamard(4);
H'*H
```

## See also

[magic](magic) · [pascal](pascal)
