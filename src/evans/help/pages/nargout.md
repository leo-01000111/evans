# nargout

How many outputs a function returns.

## Syntax

    n = nargout(fn)

## Description

`fn` is a function handle or the name of a function. The answer is the number of outputs the function declares. A function whose last output is `varargout` gives a negative number: minus the number of declared outputs, so `function varargout = f(x)` is -1 and `function [a, varargout] = f(x)` is -2. An anonymous function gives 1.

Inside a function, plain `nargout` is the number of outputs the current call asked for, while `nargout('name')` and `nargout(@name)` still ask about a function, as in MATLAB. The same holds for [nargin](nargin).

Limits of Evans:

- A function that is part of Evans itself, such as `nargout('max')`, stops with "nargout can't tell how many outputs this function returns."; only your own functions and anonymous functions have an answer.

## Example

```matlab
f = @(a, b) a + b;
nargout(f)
```

Prints 1.

## See also

[nargin](nargin) · [feval](feval) · [func2str](func2str)
