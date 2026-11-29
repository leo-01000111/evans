# atanh

Inverse hyperbolic tangent.

## Syntax

    y = atanh(x)

## Description

`atanh(x)` is the number whose `tanh` is `x`. It is `Inf` at 1 and `-Inf` at -1; past that range the answer is complex: `atanh(2)` is `0.5493 + 1.5708i`.

## Example

```matlab
atanh([0 0.5 2])
```

## See also

[asinh](asinh) · [acosh](acosh)
