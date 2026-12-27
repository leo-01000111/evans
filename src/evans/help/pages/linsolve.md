# linsolve

Solve a system of linear equations.

## Syntax

    x = linsolve(A, b)

## Description

`linsolve(A, b)` solves `A*x = b`, as `A\b` does. With more equations than unknowns the answer is the least-squares one.

## Example

```matlab
linsolve([2 0; 0 4], [2; 4])
```

## See also

[inv](inv) · [rcond](rcond)
