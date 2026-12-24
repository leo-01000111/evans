# pdepe

Solve a parabolic partial differential equation in one space dimension.

## Syntax

    sol = pdepe(m, pdefun, icfun, bcfun, xmesh, tspan)
    sol = pdepe(m, pdefun, icfun, bcfun, xmesh, tspan, options)

## Description

`pdepe` solves `c*u_t = x^-m * d/dx(x^m * f) + s`. `m` is 0 for a slab, 1 for a cylinder and 2 for a sphere.

- `[c, f, s] = pdefun(x, t, u, dudx)` gives the three terms, each with one element per equation.
- `u0 = icfun(x)` gives the start values.
- `[pl, ql, pr, qr] = bcfun(xl, ul, xr, ur, t)` gives the boundary conditions `p + q*f = 0` at the left and right ends. With `m > 0` and `xmesh(1) = 0`, the left one is not used: nothing flows through the centre.

`sol(i, j)` is the solution at `tspan(i)` and `xmesh(j)`; with several equations it is `sol(i, j, k)`. `tspan` and `xmesh` need at least three increasing values. `options` is an `odeset` struct, of which `RelTol` and `AbsTol` are used. The error in space depends on the mesh, so check a result by making the mesh finer. Event functions are not supported.

## Example

```matlab
x = linspace(0, 1, 20);
t = linspace(0, 0.5, 5);
heat = @(x, t, u, dudx) deal(1, dudx, 0);
start = @(x) sin(pi*x);
ends = @(xl, ul, xr, ur, t) deal(ul, 0, ur, 0);
sol = pdepe(0, heat, start, ends, x, t);
surf(x, t, sol)
```

## See also

[bvp4c](bvp4c)
