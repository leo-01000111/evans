# xor

Logical exclusive OR.

## Syntax

    C = xor(A, B)

## Description

`xor(A, B)` is true where exactly one of `A` and `B` is nonzero, element by element. A scalar pairs with every element of the other input, and arrays of compatible sizes expand as in arithmetic. The result is logical. A `NaN` cannot be read as true or false, so it is an error.

## Example

```matlab
xor(true, false)
xor([1 0 2], [1 1 0])
```

## See also

[bitxor](bitxor) · [logical](logical) · [all](all)
