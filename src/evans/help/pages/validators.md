# validators

Checks that stop with a clear message when an input is not what it should be.

## Syntax

    mustBeNumeric(x)
    mustBePositive(x)
    mustBeNonnegative(x)
    mustBeInteger(x)
    mustBeFinite(x)
    mustBeGreaterThan(x, c)
    mustBeInRange(x, low, high)
    mustBeMember(x, set)
    mustBeText(x)
    mustBeNonempty(x)

## Description

Each looks at every element, returns nothing when all is well, and stops with an error otherwise. They are made for the [arguments](arguments) block of a function, and can be called on their own.

Of the numbers: `mustBeNumeric`, `mustBeNumericOrLogical`, `mustBeFloat`, `mustBeReal`, `mustBeFinite`, `mustBeNonNan`, `mustBeInteger`, `mustBePositive`, `mustBeNegative`, `mustBeNonnegative`, `mustBeNonpositive`, `mustBeNonzero`.

Against a value: `mustBeGreaterThan`, `mustBeGreaterThanOrEqual`, `mustBeLessThan`, `mustBeLessThanOrEqual`, `mustBeInRange`, `mustBeMember`.

Of the size: `mustBeNonempty`, `mustBeScalarOrEmpty`, `mustBeVector`. Of text and files: `mustBeText`, `mustBeTextScalar`, `mustBeNonzeroLengthText`, `mustBeFile`, `mustBeFolder`. Of the class: `mustBeA(x, 'double')`.

## Example

```matlab
mustBePositive([1 2 3])
try
    mustBeInteger(2.5)
catch err
    disp(err.message)
end
```

## See also

[arguments](arguments) · [validateattributes](validateattributes) · [validatestring](validatestring) · [inputParser](inputParser)
