# tanh

Hyperbolic tangent.

## Syntax

    y = tanh(x)

## Description

`tanh(x)` is `sinh(x)./cosh(x)`; it runs from -1 to 1.

## Example

```matlab
x = linspace(-3, 3);
plot(x, tanh(x))
```

## See also

[sinh](sinh) · [cosh](cosh) · [atanh](atanh)
