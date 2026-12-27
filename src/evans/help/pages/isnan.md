# isnan

Which elements are not a number.

## Syntax

    B = isnan(A)

## Description

`NaN` stands for a missing or undefined value, such as `0/0`. It is not equal to anything, itself included, so `x == NaN` is never true: test with `isnan`.

## Example

```matlab
x = [1 NaN 3];
x(isnan(x)) = 0
```

## See also

[nan](nan) · [isinf](isinf) · [ismissing](ismissing)
