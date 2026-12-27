# reallog

A natural logarithm that refuses negative numbers.

## Syntax

    y = reallog(x)

## Description

`reallog(x)` is `log(x)`, except that it stops with an error when an element is negative instead of giving a complex number.

## Example

```matlab
reallog([1 10 100])
```

## See also

[log](log) · [realsqrt](realsqrt) · [realpow](realpow)
