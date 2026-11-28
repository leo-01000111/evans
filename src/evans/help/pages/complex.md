# complex

Make a complex number from its real and imaginary parts.

## Syntax

    z = complex(a, b)
    z = complex(a)

## Description

`complex(a, b)` is `a + b*1i` for real `a` and `b` of the same size (or one of them a scalar). Unlike `a + b*1i`, the result stays complex when `b` is zero: `isreal(complex(1, 0))` is false. Arithmetic on it gives an ordinary number again. `complex(a)` is `complex(a, 0)`.

## Example

```matlab
z = complex(3, 4)
isreal(complex(1, 0))
isreal(1 + 0i)
```

## See also

[abs](abs)
