# rssq

The root of the sum of squares.

## Syntax

    y = rssq(x)

## Description

`rssq(x)` is `sqrt(sum(abs(x).^2))`, for each column of a matrix. For a vector it equals `norm(x)`.

## Example

```matlab
rssq([3 4])
```

## See also

[rms](rms) · [norm](norm) · [sum](sum)
