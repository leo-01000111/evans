# sin

Sine of an angle in radians.

## Syntax

    y = sin(x)

## Description

`sin(x)` takes the sine of each element of `x`, in radians. For degrees use [sind](sind). `sin(pi)` is about `1.2e-16` rather than 0, because `pi` itself is rounded. A complex or symbolic `x` works too.

## Example

```matlab
t = linspace(0, 2*pi, 200);
plot(t, sin(t))
```

## See also

[cos](cos) · [tan](tan) · [asin](asin) · [sind](sind)
