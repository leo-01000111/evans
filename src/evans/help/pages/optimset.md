# optimset

Options for the optimisation functions.

## Syntax

    options = optimset('Name', value, ...)

## Description

The options go in as the last argument of [fminsearch](fminsearch), [fzero](fzero) and their relatives. `TolX` and `TolFun` say when to stop, `MaxIter` how long to try, and `Display` whether to report.

## Example

```matlab
options = optimset('TolX', 1e-10);
x = fzero(@cos, [1 2], options)
```

## See also

[fminsearch](fminsearch) · [fzero](fzero) · [odeset](odeset)
