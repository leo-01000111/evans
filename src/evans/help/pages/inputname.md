# inputname

The name of the variable a function was called with.

## Syntax

    s = inputname(k)

## Description

Inside a function, `inputname(k)` is the name of the caller's variable passed as input `k`. It is `''` when the input was an expression or a number, or when one line calls the function several times with different names.

## Example

```matlab
function show(v)
    disp(inputname(1))
end

speed = 3;
show(speed)
```

## See also

[nargin](nargin)
