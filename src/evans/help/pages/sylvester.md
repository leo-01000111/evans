# sylvester

Solve the Sylvester equation.

## Syntax

    X = sylvester(A, B, C)

## Description

`X` solves `A*X + X*B = C`. There is one solution when no eigenvalue of `A` is minus an eigenvalue of `B`. [lyap](lyap) solves the case that stability needs.

## Example

```matlab
A = [1 0; 0 2];
B = [3 0; 0 4];
X = sylvester(A, B, [4 5; 5 6])
```

## See also

[lyap](lyap) · [dlyap](dlyap) · [eig](eig)
