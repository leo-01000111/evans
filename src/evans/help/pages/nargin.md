# nargin

How many inputs a function takes.

## Syntax

    n = nargin(fn)

## Description

`fn` is a function handle or a name. A function with `varargin` gives a negative number: minus one more than the named inputs. Inside a function, plain `nargin` is the number of inputs of the current call, as in MATLAB, while `nargin('name')` and `nargin(@name)` still ask about a function ([nargout](nargout) does the same for outputs).

## Example

```matlab
f = @(a, b, c) a + b + c;
nargin(f)
```

## See also

[nargout](nargout) · [feval](feval) · [func2str](func2str)
