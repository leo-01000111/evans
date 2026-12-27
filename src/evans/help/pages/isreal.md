# isreal

Whether a value is stored without an imaginary part.

## Syntax

    tf = isreal(x)

## Description

`isreal(x)` is true for numbers without an imaginary part and for text. It is about the whole array: one complex element makes it false. A number built with `complex(1, 0)` counts as complex.

## Example

```matlab
isreal([1 2 3])
isreal([1 2i])
```

## See also

[imag](imag) · [real](real) · [complex](complex) · [isnumeric](isnumeric)
