# narginchk

Check how many inputs a function was given.

## Syntax

    narginchk(low, high)

## Description

Fewer than `low` or more than `high` inputs are an error of the function that calls it.

## Example

```matlab
function y = scaled(x, k)
narginchk(2, 2)
y = k*x;
end
y = scaled(3, 2)
```

## See also

[validatestring](validatestring)
