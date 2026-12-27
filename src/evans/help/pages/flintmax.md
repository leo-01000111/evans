# flintmax

Largest consecutive integer in floating point.

## Syntax

    v = flintmax
    v = flintmax('single')

## Description

Above `flintmax` not every integer can be stored: 2^53 for double and 2^24 for single. For larger whole numbers use [int64](int64) or [uint64](uint64), which are exact; write the number inside the brackets, `int64(9007199254740993)`, because anywhere else it is a double first.

## Example

```matlab
flintmax
flintmax('single')
```

## See also

[intmax](intmax) · [realmax](realmax)
