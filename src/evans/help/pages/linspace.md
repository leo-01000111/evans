# linspace

Row vector of evenly spaced points between two end values, both included (a matrix, one row each, for vector end values).

## Syntax

    y = linspace(a, b)
    y = linspace(a, b, n)

## Description

`linspace(a, b, n)` returns a row vector of `n` points, the first equal to `a` and the last equal to `b`, with spacing `(b - a)/(n - 1)`. Without `n` you get 100 points.

Use it to build a time vector for a simulation, or any grid where you care about the number of points rather than the step. The colon operator `a:h:b` fixes the step instead, and may stop short of `b`.

`a` and `b` can also be vectors of the same length (or one of them a scalar): `linspace([1; 2], [5; 6], 3)` is the 2-by-3 matrix `[1 3 5; 2 4 6]`, one row of points for each pair.

For points spread evenly on a logarithmic scale, as frequency grids are, use [logspace](logspace).

## Example

```matlab
t = linspace(0, 5, 6)
```

```matlab
G = tf(1, [1 2 1]);
t = linspace(0, 10, 501);
y = step(G, t);
fprintf('%d samples, y(end) = %.4f\n', numel(y), y(end))
```

`linspace(a, b, 1)` returns `b`, the upper limit.

## See also

[logspace](logspace) · [step](step) · [lsim](lsim) · [plot](plot) · [zeros](zeros)
