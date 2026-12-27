# hilb

The Hilbert matrix.

## Syntax

    H = hilb(n)

## Description

`hilb(n)` has the elements `1/(i + j - 1)`. It is a well-known example of a badly conditioned matrix. [invhilb](invhilb) gives its exact inverse.

## Example

```matlab
hilb(3)
cond(hilb(8))
```

## See also

[invhilb](invhilb) · [cond](cond) · [magic](magic)
