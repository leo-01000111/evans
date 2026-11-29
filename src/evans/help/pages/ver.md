# ver

Version information.

## Syntax

    ver
    v = ver
    v = ver('evans')

## Description

`ver` prints Evans' name and version. `v = ver` returns a struct with the fields `Name` (`'Evans'`), `Version`, `Release` and `Date`; `Release` and `Date` are empty. `ver('evans')` does the same. For any other name, such as `ver('control')`, the answer is empty: Evans does not report MATLAB's toolboxes, so `isempty(ver('control'))` tells that no toolbox of that name is installed.

## Example

```matlab
v = ver;
v.Name
```

Prints `Evans`.

## See also

[version](version) · [matlabroot](matlabroot)
