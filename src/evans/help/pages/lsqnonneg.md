# lsqnonneg

Least squares without negative answers.

## Syntax

    x = lsqnonneg(C, d)
    [x, resnorm] = lsqnonneg(C, d)

## Description

`x` makes `norm(C*x - d)` as small as it gets with every element zero or more. `resnorm` is that norm squared.

## Example

```matlab
x = lsqnonneg([1 0; 1 1; 0 1], [2; 1; -1])
```

## See also

[linsolve](linsolve) · [polyfit](polyfit) · [pinv](pinv)
