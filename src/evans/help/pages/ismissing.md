# ismissing

Which elements are missing.

## Syntax

    tf = ismissing(A)

## Description

NaN, NaT, `<missing>` and, in a cell array of text, the empty text count as missing. `rmmissing` drops them and `fillmissing` replaces them.

## Example

```matlab
tf = ismissing([1 NaN 3])
```

## See also

[rmmissing](rmmissing) · [fillmissing](fillmissing)
