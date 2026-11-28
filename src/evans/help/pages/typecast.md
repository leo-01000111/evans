# typecast

Read the same bytes as another numeric class.

## Syntax

    Y = typecast(X, type)

## Description

`typecast(X, type)` keeps the bytes of the scalar or vector `X` and reads them as `type`: `'double'`, `'single'` or an integer class such as `'uint8'` or `'int32'`. No value is converted, so `typecast(single(1), 'uint32')` is 1065353216, the bit pattern of 1.0; `cast` is the function that converts values. The number of elements changes with the size of the class, and the bytes must fill a whole number of elements. A column stays a column.

## Example

```matlab
typecast(single(1), 'uint32')
typecast(uint8([1 0 0 0]), 'uint32')
```

## See also

[cast](cast) · [uint8](uint8) · [single](single)
