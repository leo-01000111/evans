# polyfit

Fit a polynomial to data by least squares.

## Syntax

    p = polyfit(x, y, n)
    [p, S] = polyfit(x, y, n)
    [p, S, mu] = polyfit(x, y, n)

## Description

`p` holds the `n + 1` coefficients of the polynomial of degree `n` that comes closest to the points, highest power first, ready for [polyval](polyval). A straight line is `n = 1`: `p(1)` is the slope and `p(2)` the value at `x = 0`.

`S` is for `polyval(p, x, S)`, which then also gives an error estimate. With `mu`, the fit is done on `(x - mu(1))/mu(2)`, which is more accurate when `x` is large or far from zero; evaluate it with `polyval(p, x, [], mu)`.

`x` and `y` need the same number of elements.

## Example

```matlab
x = 0:4;
y = [1.1 2.9 5.2 7.1 8.8];
p = polyfit(x, y, 1)
yfit = polyval(p, x);
```

The line is close to `y = 1.96x + 1.1`.

## See also

[polyval](polyval) · [fit](fit) · [fitlm](fitlm) · [roots](roots) · [interp1](interp1)
