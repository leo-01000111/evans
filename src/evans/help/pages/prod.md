# prod

Product of the elements.

## Syntax

    P = prod(X)
    P = prod(X, dim)

## Description

For a vector, `prod(X)` multiplies all its elements; for a matrix it gives one product per column. `prod(X, 2)` gives one per row.

## Example

```matlab
prod([1 2 3 4])
prod([1 2; 3 4], 2)
```

## See also

[sum](sum) · [cumprod](cumprod) · [factorial](factorial)
