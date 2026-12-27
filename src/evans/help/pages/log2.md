# log2

Base-2 logarithm of each element.

## Syntax

    Y = log2(X)
    [F, E] = log2(X)

## Description

`log2(X)` returns the base-2 logarithm of every element of `X`, with the same size as `X`: `log2(1024)` is 10, `log2(3)` prints `1.5850`, and `log2([1 2 4 0.5])` is `0 1 2 -1`. An empty input gives an empty result.

Zero, negative and complex input:

- `log2(0)` is `-Inf` (no error) and `log2(Inf)` is `Inf`.
- A negative number gives a complex result instead of `NaN`: `log2(-8)` prints `3.0000 + 4.5324i`.
- A complex number is accepted: `log2(1+1i)` prints `0.5000 + 1.1331i`.

A `single` input gives a `single`: `class(log2(single(100)))` is `'single'`. Text, a cell array or a struct stops with "Undefined function 'log2' for input arguments of type 'char'." (with its own type), and `log2(1, 2)` with "Too many input arguments."

A symbolic input stays symbolic: `log2(sym('x'))` prints `log(x)/log(2)`.

`[F, E] = log2(X)` splits real numbers into `X = F.*2.^E`, where `F` is from 0.5 up to (not including) 1 in size and `E` is whole. For 0, `Inf` and `NaN`, `F` is the number itself and `E` is 0.

Limits of Evans:

- An integer input gives a `double`: `log2(int8(8))` is 3.

## Example

```matlab
log2([1 2 4 8 1024])
log2(0)
```

The first line prints `0 1 2 3 10`, the second `-Inf`.

## See also

[log10](log10) · [exp](exp) · [sqrt](sqrt) · [abs](abs) · [nthroot](nthroot)
