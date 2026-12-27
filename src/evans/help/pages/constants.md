# constants

The numbers that have a name.

## Syntax

    pi
    i, j
    Inf
    NaN
    eps

## Description

- `pi` is 3.1416 and so on
- `i` and `j` are the imaginary unit; `3 + 2i` is safer than `3 + 2*i`, because a loop may have used `i`
- `Inf` is what `1/0` gives, larger than every number
- `NaN` stands for no number, as in `0/0`. It is not equal to anything, itself included: test with [isnan](isnan)
- `eps` is the gap between 1 and the next number, about 2.2e-16

`Inf(2, 3)` and `NaN(2, 3)` fill a matrix. A variable with one of these names hides the constant until [clear](clear) removes it. There is no `e`: write `exp(1)`.

## Example

```matlab
x = [1 NaN 3];
mean(x(~isnan(x)))
abs(3 + 4i)
```

## See also

[eps](eps) · [isnan](isnan) · [isinf](isinf) · [exp](exp)
