# arguments

Declare and check the inputs of a function.

## Syntax

    arguments
        name (rows, cols) class {validators} = default
    end

## Description

The block comes first in a function. Each line may give a size, a class to convert to, functions such as `mustBePositive`, and a default that makes the input optional. `opts.Name` declares a name-value argument, passed as `f(x, Name=3)`.

## Example

```matlab
function y = scaled(x, opts)
    arguments
        x double
        opts.Gain (1,1) double {mustBePositive} = 1
    end
    y = opts.Gain*x;
end
y = scaled(3, Gain=2)
```

## See also

[narginchk](narginchk)
