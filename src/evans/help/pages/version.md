# version

The version of Evans.

## Syntax

    v = version
    v = version('-release')
    [v, d] = version
    d = version('-description')

## Description

`version` returns Evans' version number as text, for example `'0.32.0'`. It is not MATLAB's version number: code that tests it against a MATLAB release (`version('-release')` giving `'2023a'`) sees Evans' number instead, so test for the function you need with [exist](exist) rather than for a release. `'-release'` gives the same text; `'-description'` gives `'Evans'`. The second output of `[v, d] = version` is an empty text, as Evans has no release date to report.

## Example

```matlab
v = version;
ischar(v)
```

Prints 1.

## See also

[ver](ver) · [matlabroot](matlabroot) · [computer](computer)
