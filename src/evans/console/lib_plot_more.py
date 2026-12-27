"""
More plots.
===========
Plots of functions (``fsurf``, ``fcontour``, ``fimplicit``), of matrices
(``spy``, ``pcolor``), of triangles (``trisurf``), shapes to plot
(``sphere``, ``rectangle``), lines that grow (``animatedline``) and pictures
read from files. Each works out its data and hands it to a plot
:mod:`.lib_plot` already draws.
"""

from __future__ import annotations

import math
import os

import numpy as np

from .figures import FigureSpec
from .lib_plot import _nice_levels, _options
from .lib_stats import _out
from .matlab_runtime import (
    MatlabError,
    _as2d,
    _as_text,
    _is_sym,
    _nargout,
    _normalise,
    _numel,
    _scalar_of,
)


def _numbers(args) -> tuple[list, list]:
    """Leading numbers, and what follows from the first text on."""
    for k, a in enumerate(args):
        if isinstance(a, str):
            return list(args[:k]), list(args[k:])
    return list(args), []


def _flat(x) -> np.ndarray:
    return np.asarray(x, float).reshape(-1, order="F")


def _cubic(x: np.ndarray) -> np.ndarray:
    x = np.abs(x)
    return np.where(x <= 1, 1.5 * x ** 3 - 2.5 * x ** 2 + 1, np.where(
        x <= 2, -0.5 * x ** 3 + 2.5 * x ** 2 - 4 * x + 2, 0.0))


#: Interpolation kernel and its width, by ``imresize`` method.
_KERNELS = {
    "nearest": (lambda x: ((x >= -0.5) & (x < 0.5)).astype(float), 1.0),
    "bilinear": (lambda x: np.maximum(1 - np.abs(x), 0.0), 2.0),
    "bicubic": (_cubic, 4.0),
}


def _resample(a: np.ndarray, axis: int, n: int, scale: float,
              method: str) -> np.ndarray:
    """``a`` with ``n`` samples along ``axis``."""
    kernel, width = _KERNELS[method]
    shrink = scale if scale < 1 and method != "nearest" else 1.0
    width /= shrink
    u = (np.arange(1, n + 1)) / scale + 0.5 * (1 - 1 / scale)
    left = np.floor(u - width / 2)
    index = left[:, None] + np.arange(int(np.ceil(width)) + 2)
    weight = shrink * kernel(shrink * (u[:, None] - index))
    weight /= weight.sum(axis=1, keepdims=True)
    m = a.shape[axis]                            # mirrored past the edges
    k = np.mod(index - 1, 2 * m).astype(int)
    k = np.where(k >= m, 2 * m - 1 - k, k)
    moved = np.moveaxis(a, axis, 0)
    return np.moveaxis(np.einsum("ij,ij...->i...", weight, moved[k]), 0, axis)


def _half_up(v: float) -> int:
    return int(np.floor(v + 0.5))


class MorePlotLibrary:
    """See the module's docstring."""

    # ── functions of one and two variables ──────────────────────

    def _surface_of(self, f, X, Y, who: str) -> np.ndarray:
        """``f(X, Y)`` for a handle or a symbolic expression."""
        if _is_sym(f):
            from .symbolic import matlab_function, symvar
            names = symvar(f)
            if len(names) > 2:
                raise MatlabError(f"{who} needs an expression in two "
                                  f"variables.")
            if not names:
                return np.full(X.shape, float(self.f_double(f)))
            if len(names) == 1:
                return np.asarray(matlab_function(self.rt, f)(
                    X if str(names[0]) != "y" else Y), float)
            return np.asarray(matlab_function(self.rt, f)(X, Y))
        if not callable(f):
            raise MatlabError(f"{who}: the first input must be a function "
                              f"handle or a symbolic expression.")
        Z = np.asarray(self.rt.call(f, (X, Y), nargout=1))
        if Z.size == 1 and X.size > 1:
            # Not written elementwise: ask point by point.
            Z = np.array([[float(np.real(_scalar_of(self.rt.call(
                f, (float(x), float(y)), nargout=1))))
                for x, y in zip(r, s, strict=True)]
                for r, s in zip(X, Y, strict=True)])
        return Z

    @staticmethod
    def _span(given, default=(-5.0, 5.0)) -> tuple:
        if given is None:
            return (*default, *default)
        v = _flat(given)
        if v.size == 2:
            return (*v, *v)
        if v.size == 4:
            return tuple(v)
        raise MatlabError("The interval must be [min max] or "
                          "[xmin xmax ymin ymax].")

    def _mesh_of(self, args, who: str, n: int):
        """The grid and values an ``fsurf``-like plot draws, and the rest of
        its options."""
        args, handle = self._target(args)
        numbers, rest = _numbers(args)
        if not numbers:
            raise MatlabError(f"{who} needs a function.")
        if len(rest) >= 2:
            for k in range(0, len(rest) - 1, 2):
                if str(rest[k]).lower() == "meshdensity":
                    n = int(_scalar_of(rest[k + 1]))
                    rest = rest[:k] + rest[k + 2:]
                    break
        fs = [numbers.pop(0)]
        while numbers and (callable(numbers[0]) or _is_sym(numbers[0])):
            fs.append(numbers.pop(0))
        span = self._span(numbers[0] if numbers else None)
        x = np.linspace(span[0], span[1], n)
        y = np.linspace(span[2], span[3], n)
        X, Y = np.meshgrid(x, y)
        if len(fs) not in (1, 3):
            raise MatlabError(f"{who} takes one function, or three for a "
                              f"parametric surface.")

        def values(f):
            Z = self._surface_of(f, X, Y, who)
            if np.iscomplexobj(Z):
                Z = np.where(np.abs(Z.imag) < 1e-12, Z.real, np.nan)
            return np.broadcast_to(np.asarray(Z, float), X.shape).copy()
        if len(fs) == 3:
            return [values(f) for f in fs], rest
        return [X, Y, values(fs[0])], rest

    def f_fsurf(self, *args):
        """``fsurf(f)``, ``fsurf(f, [xmin xmax ymin ymax])``."""
        grid, rest = self._mesh_of(args, "fsurf", 35)
        self.f_surf(*grid, *rest)

    def f_fmesh(self, *args):
        grid, rest = self._mesh_of(args, "fmesh", 35)
        self.f_mesh(*grid, *rest)

    def f_fcontour(self, *args):
        """``fcontour(f)``; ``'Fill', 'on'`` and ``'LevelList', v``."""
        grid, rest = self._mesh_of(args, "fcontour", 101)
        fill, keep = False, []
        rest = list(rest)
        if len(rest) % 2:
            keep.append(rest.pop(0))
        for k in range(0, len(rest) - 1, 2):
            if str(rest[k]).lower() == "fill":
                v = rest[k + 1]
                fill = v.lower() == "on" if isinstance(v, str) else bool(v)
            else:
                keep += rest[k:k + 2]
        (self.f_contourf if fill else self.f_contour)(*grid, *keep)

    def f_fimplicit(self, *args):
        """``fimplicit(f)``: the curve ``f(x, y) = 0``."""
        args = [self._level_form(a) for a in args]
        (X, Y, Z), rest = self._mesh_of(args, "fimplicit", 201)
        M = np.asarray(_zero_curves(X, Y, Z), float)
        given, opts = ([rest[0]], rest[1:]) if len(rest) % 2 else ([], rest)
        self.f_plot(M[0], M[1], *given, *opts)

    @staticmethod
    def _level_form(a):
        """``x^2 + y^2 == 1`` as ``x^2 + y^2 - 1``."""
        if _is_sym(a):
            import sympy as sp

            from .symbolic import Sym
            if isinstance(a.expr, sp.Equality):
                return Sym(a.expr.lhs - a.expr.rhs)
        return a

    def f_fplot(self, *args):
        """``fplot(f, [a b])``: see :func:`.symbolic.fplot`."""
        from .symbolic import fplot
        args, _ = self._target(args)
        if not args:
            raise MatlabError("fplot needs a function.")
        fplot(self.rt, *args)

    def f_fplot3(self, fx, fy, fz, *args):
        """``fplot3(x, y, z, [a b])``: a curve in space."""
        lo, hi = -5.0, 5.0
        args = list(args)
        if args and not isinstance(args[0], str):
            lo, hi = _flat(args.pop(0))
        t = np.linspace(lo, hi, 600)
        self.f_plot3(*(self._curve(f, t) for f in (fx, fy, fz)), *args)

    def _curve(self, f, t: np.ndarray) -> np.ndarray:
        if _is_sym(f):
            from .symbolic import matlab_function
            y = matlab_function(self.rt, f)(t) if f.free() \
                else float(self.f_double(f))
        else:
            y = self.rt.call(f, (t,), nargout=1)
        y = np.asarray(y)
        if np.iscomplexobj(y):
            y = np.where(np.abs(y.imag) < 1e-12, y.real, np.nan)
        return np.broadcast_to(np.asarray(y, float), t.shape)

    # ── matrices ────────────────────────────────────────────────

    def f_spy(self, S, *args):
        """``spy(S)``: a dot at each nonzero, and how many there are."""
        A = getattr(S, "m", None)
        if A is not None:
            C = A.tocoo()
            i, j, shape = C.row, C.col, C.shape
        else:
            M = _as2d(np.asarray(S))
            i, j = np.nonzero(M)
            shape = M.shape
        spec, size = "", None
        for a in args:
            if isinstance(a, str):
                spec = a
            else:
                size = float(_scalar_of(a))
        if not any(c in spec for c in ".ox+*sdv^<>ph"):
            spec += "."
        if size is None:
            size = max(2.0, min(7.0, 200.0 / max(*shape, 1)))
        self.f_plot(j + 1.0, i + 1.0, spec or ".", "MarkerSize", size)
        ax = self.rt.figures.current.extra
        ax["ydir"] = "reverse"
        ax["xlim"] = (0.0, shape[1] + 1.0)
        ax["ylim"] = (0.0, shape[0] + 1.0)
        ax["aspect"] = "equal"
        self.f_xlabel(f"nz = {i.size}")

    def f_pcolor(self, *args):
        """``pcolor(C)``, ``pcolor(X, Y, C)``: a surface seen from above."""
        numbers, rest = _numbers(args)
        if len(numbers) == 1:
            C = _as2d(np.asarray(numbers[0], float))
            X, Y = np.meshgrid(np.arange(1.0, C.shape[1] + 1),
                               np.arange(1.0, C.shape[0] + 1))
        elif len(numbers) == 3:
            X, Y, C = numbers
            C = _as2d(np.asarray(C, float))
        else:
            raise MatlabError("pcolor needs C, or X, Y and C.")
        self.f_surf(X, Y, np.zeros(C.shape), C, *rest)
        ax = self.rt.figures.current
        ax.extra["view"] = (0.0, 90.0)

    # ── surfaces and lines in space ─────────────────────────────

    def f_contour3(self, *args):
        """``contour3(Z)``, ``contour3(X, Y, Z, n)``: level lines at their
        own heights."""
        args, _handle = self._target(args)
        data, props, _flags = _options(args)
        numbers = [d for d in data if not isinstance(d, str)]
        if len(numbers) in (1, 2):
            Z = _as2d(np.asarray(numbers[0], float))
            X, Y = np.meshgrid(np.arange(1.0, Z.shape[1] + 1),
                               np.arange(1.0, Z.shape[0] + 1))
            given = numbers[1] if len(numbers) == 2 else None
        elif len(numbers) in (3, 4):
            X, Y, Z = (_as2d(np.asarray(a, float)) for a in numbers[:3])
            if 1 in X.shape and 1 not in Z.shape:
                X, Y = np.meshgrid(X.reshape(-1), Y.reshape(-1))
            given = numbers[3] if len(numbers) == 4 else None
        else:
            raise MatlabError("contour3 needs Z, or X, Y and Z.")
        lo, hi = float(np.nanmin(Z)), float(np.nanmax(Z))
        if given is None:
            levels = _nice_levels(lo, hi)
        elif _numel(given) == 1:
            levels = _nice_levels(lo, hi, int(_scalar_of(given)))
        else:
            levels = np.unique(_flat(given))
        label = props.pop("label", "")
        spec = FigureSpec("xy")
        spec.add(X, Y, label, "contour3", z=Z, levels=levels,
                 zrange=(lo, hi), **props)
        self.rt.figures.collect(spec)

    def f_stem3(self, *args):
        """``stem3(z)``, ``stem3(x, y, z)``: a stalk from the floor."""
        numbers, rest = _numbers(args)
        if len(numbers) == 1:
            Z = _as2d(np.asarray(numbers[0], float))
            X, Y = np.meshgrid(np.arange(1.0, Z.shape[1] + 1),
                               np.arange(1.0, Z.shape[0] + 1))
        elif len(numbers) == 3:
            X, Y, Z = (np.asarray(a, float) for a in numbers)
        else:
            raise MatlabError("stem3 needs z, or x, y and z.")
        x, y, z = _flat(X), _flat(Y), _flat(Z)
        gap = np.full(x.size, np.nan)
        rest = [a for a in rest if str(a).lower() != "filled"]
        held = self.rt.figures.hold
        self.f_plot3(*(np.column_stack(c).reshape(-1) for c in (
            (x, x, gap), (y, y, gap), (np.zeros(x.size), z, gap))), *rest)
        color = self.rt.figures.current.traces[-1].props.get("color")
        self.rt.figures.hold = True
        try:
            self.f_plot3(x, y, z, "o", *(["Color", color] if color else
                                         ["Color", "#0072BD"]))
        finally:
            self.rt.figures.hold = held

    def f_waterfall(self, *args):
        """Each row of ``Z`` as a line of its own."""
        numbers, rest = _numbers(args)
        if len(numbers) == 1:
            Z = _as2d(np.asarray(numbers[0], float))
            X, Y = np.meshgrid(np.arange(1.0, Z.shape[1] + 1),
                               np.arange(1.0, Z.shape[0] + 1))
        elif len(numbers) >= 3:
            X, Y, Z = (_as2d(np.asarray(a, float)) for a in numbers[:3])
            if 1 in X.shape:
                X, Y = np.meshgrid(X.reshape(-1), Y.reshape(-1))
        else:
            raise MatlabError("waterfall needs Z, or X, Y and Z.")
        low = np.nanmin(Z)
        self.f_plot3(*(np.hstack([a[:, :1], a, a[:, -1:]]).T for a in (X, Y)),
                     np.hstack([np.full((len(Z), 1), low), Z,
                                np.full((len(Z), 1), low)]).T, *rest)

    def f_comet(self, *args):
        """The curve ``comet`` leaves; Evans draws it at once."""
        numbers, _rest = _numbers(args)
        self.f_plot(*numbers[:2])

    def f_comet3(self, *args):
        numbers, _rest = _numbers(args)
        self.f_plot3(*numbers[:3])

    # ── triangles ───────────────────────────────────────────────

    def f_triplot(self, tri, x, y, *args):
        """``triplot(T, x, y)``: the edges of the triangles."""
        T = _as2d(np.asarray(tri, float)).astype(int) - 1
        x, y = _flat(x), _flat(y)
        edges = np.unique(np.sort(np.vstack(
            [T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), axis=1), axis=0)
        gap = np.full(len(edges), np.nan)
        px, py = (np.column_stack([v[edges[:, 0]], v[edges[:, 1]], gap])
                  .reshape(-1) for v in (x, y))
        self.f_plot(px, py, *args)

    def _triangles(self, args, face: str | None):
        numbers, rest = _numbers(args)
        if len(numbers) < 4:
            raise MatlabError("The triangles and x, y and z are needed.")
        T = _as2d(np.asarray(numbers[0], float)).astype(int) - 1
        x, y, z = (_flat(a) for a in numbers[1:4])
        c = _flat(numbers[4]) if len(numbers) > 4 else z
        X, Y, Z = (_normalise(v[T].T) for v in (x, y, z))
        if not self.rt.figures.hold:
            self.f_cla()
        self.f_patch(X, Y, Z, _normalise(c[T].T), *(
            ["FaceColor", face] if face else []), *rest)
        extra = self.rt.figures.current.extra
        extra.setdefault("view", (-37.5, 30.0))
        extra.setdefault("grid", True)

    def f_trisurf(self, *args):
        """``trisurf(T, x, y, z)``: triangles coloured by their height."""
        self._triangles(args, None)

    def f_trimesh(self, *args):
        numbers, rest = _numbers(args)
        if len(numbers) == 3:
            self.f_triplot(*numbers, *rest)
        else:
            self._triangles(args, "none")

    # ── shapes ──────────────────────────────────────────────────

    def _shape(self, X, Y, Z, nargout: int):
        if nargout:
            return tuple(_out(a) for a in (X, Y, Z))[:nargout]
        self.f_surf(X, Y, Z)
        return None

    @_nargout
    def f_sphere(self, n=20, nargout=0):
        """``[X, Y, Z] = sphere(n)``: a unit sphere of n-by-n faces."""
        n = int(_scalar_of(n))
        theta = np.linspace(-np.pi, np.pi, n + 1)
        phi = np.linspace(-np.pi / 2, np.pi / 2, n + 1)[:, None]
        c = np.cos(phi)
        c[[0, -1]] = 0
        s = np.sin(theta)
        s[[0, -1]] = 0
        return self._shape(c * np.cos(theta), c * s,
                           np.sin(phi) * np.ones(n + 1), nargout)

    @_nargout
    def f_ellipsoid(self, xc, yc, zc, xr, yr, zr, n=20, nargout=0):
        X, Y, Z = self.f_sphere(n, nargout=3)
        a = [float(_scalar_of(v)) for v in (xc, yc, zc, xr, yr, zr)]
        return self._shape(a[0] + a[3] * X, a[1] + a[4] * Y,
                           a[2] + a[5] * Z, nargout)

    @_nargout
    def f_cylinder(self, r=None, n=20, nargout=0):
        """``[X, Y, Z] = cylinder(r, n)``: ``r`` is its radius on the way
        up."""
        r = np.array([1.0, 1.0]) if r is None else _flat(r)
        r = np.repeat(r, 2) if r.size == 1 else r
        n = int(_scalar_of(n))
        theta = np.linspace(0, 2 * np.pi, n + 1)
        s = np.sin(theta)
        s[-1] = 0
        z = np.linspace(0, 1, r.size)[:, None] * np.ones(n + 1)
        return self._shape(r[:, None] * np.cos(theta), r[:, None] * s, z,
                           nargout)

    def f_rectangle(self, *args):
        """``rectangle('Position', [x y w h], 'Curvature', c)``."""
        args, _handle = self._target(args)
        pos, curve = [0.0, 0.0, 1.0, 1.0], [0.0, 0.0]
        face, edge, rest = "none", "k", []
        for k in range(0, len(args) - 1, 2):
            word, v = _as_text(args[k]).lower(), args[k + 1]
            if word == "position":
                pos = _flat(v)
            elif word == "curvature":
                curve = np.broadcast_to(_flat(v), (2,))
            elif word == "facecolor":
                face = v
            elif word == "edgecolor":
                edge = v
            else:
                rest += [args[k], v]
        x, y, w, h = pos
        cx, cy = curve
        if _numel(curve) == 2 and cx == cy and cx not in (0, 1):
            cx, cy = (cx * min(w, h) / w, cy * min(w, h) / h)
        rx, ry = cx * w / 2, cy * h / 2
        if rx and ry:
            t = np.linspace(0, np.pi / 2, 24)
            corner = [(x + w - rx, y + h - ry, 0), (x + rx, y + h - ry, 1),
                      (x + rx, y + ry, 2), (x + w - rx, y + ry, 3)]
            px = np.concatenate([a + rx * np.cos(t + q * np.pi / 2)
                                 for a, _b, q in corner])
            py = np.concatenate([b + ry * np.sin(t + q * np.pi / 2)
                                 for _a, b, q in corner])
        else:
            px, py = np.array([x, x + w, x + w, x]), np.array(
                [y, y, y + h, y + h])
        look = ["EdgeColor", edge, *rest]
        if isinstance(face, str) and face == "none":
            self.f_patch(px, py, "w", "FaceColor", "none", *look)
        else:
            self.f_patch(px, py, "w", "FaceColor", face, *look)

    # ── streamlines ─────────────────────────────────────────────

    def f_streamline(self, x, y, u, v, startx, starty, *_options):
        """``streamline(X, Y, U, V, startx, starty)``: the paths a flow
        carries points along."""
        gx, gy, U, V = _flow(x, y, u, v)
        paths = [_follow(gx, gy, U, V, a, b, 1)
                 for a, b in zip(_flat(startx), _flat(starty), strict=True)]
        self._paths(paths, [])

    def f_streamslice(self, x, y, u=None, v=None, density=1.0, *_):
        """``streamslice(X, Y, U, V)``: evenly spread streamlines."""
        if u is None or v is None:
            density = 1.0 if u is None else u
            U0 = _as2d(np.asarray(x, float))
            x, y, u, v = (np.arange(1.0, U0.shape[1] + 1),
                          np.arange(1.0, U0.shape[0] + 1), x, y)
        gx, gy, U, V = _flow(x, y, u, v)
        n = max(int(12 * float(_scalar_of(density))), 2)
        seen = np.zeros((2 * n, 2 * n), bool)
        paths = []

        def cell(p):
            a = (p[:, 0] - gx[0]) / (gx[-1] - gx[0]) * 2 * n
            b = (p[:, 1] - gy[0]) / (gy[-1] - gy[0]) * 2 * n
            return (np.clip(a.astype(int), 0, 2 * n - 1),
                    np.clip(b.astype(int), 0, 2 * n - 1))
        # From the edge inwards, so that long lines come first.
        spots = sorted(((i, j) for i in range(2 * n) for j in range(2 * n)),
                       key=lambda q: min(q[0], q[1], 2 * n - 1 - q[0],
                                         2 * n - 1 - q[1]))
        for i, j in spots:
            if seen[i, j]:
                continue
            a = gx[0] + (i + 0.5) / (2 * n) * (gx[-1] - gx[0])
            b = gy[0] + (j + 0.5) / (2 * n) * (gy[-1] - gy[0])
            back = _follow(gx, gy, U, V, a, b, -1)[::-1]
            path = np.vstack([back[:-1], _follow(gx, gy, U, V, a, b, 1)])
            ci, cj = cell(path)
            # Cut where it would run into a line already there.
            start = max(len(back) - 1, 0)
            taken = seen[ci, cj]
            hits = np.flatnonzero(taken)
            lo = hits[hits < start].max(initial=-1) + 1
            hi = hits[hits > start].min(initial=len(path))
            path = path[lo:hi]
            if len(path) < 6:
                seen[i, j] = True
                continue
            ci, cj = cell(path)
            seen[ci, cj] = True
            paths.append(path)
        self._paths(paths, paths)

    def _paths(self, paths: list, arrows: list):
        xs, ys = [], []
        for p in paths:
            xs += [*p[:, 0], np.nan]
            ys += [*p[:, 1], np.nan]
        if arrows:
            every = np.vstack(paths)
            size = 0.015
            sx, sy = np.ptp(every[:, 0]) or 1.0, np.ptp(every[:, 1]) or 1.0
            for p in arrows:
                k = len(p) // 2
                d = (p[k] - p[k - 1]) / (sx, sy)
                length = math.hypot(*d)
                if not length:
                    continue
                d = d / length * size
                side = np.array([-d[1], d[0]]) * 0.6
                for wing in (p[k] - (d - side) * (sx, sy), p[k],
                             p[k] - (d + side) * (sx, sy), (np.nan,) * 2):
                    xs.append(wing[0])
                    ys.append(wing[1])
        self.f_plot(np.array(xs), np.array(ys), "Color", "#0072BD")

    # ── lines that grow ─────────────────────────────────────────

    def f_animatedline(self, *args):
        """``h = animatedline``; then ``addpoints(h, x, y)``."""
        numbers, rest = _numbers(args)
        held = self.rt.figures.hold
        self.rt.figures.hold = True
        try:
            return self.rt.call(self.f_plot, (
                *(numbers if len(numbers) >= 2 else (np.nan, np.nan)),
                *rest), nargout=1)
        finally:
            self.rt.figures.hold = held

    def _extend(self, h, new):
        for key, more in new.items():
            old = _flat(self.rt.field(h, key))
            if old.size and np.isnan(old[0]):
                old = old[1:]
            h = self.f_set(h, key, np.concatenate([old, _flat(more)])) or h

    def f_addpoints(self, h, x, y, z=None):
        self._extend(h, {"XData": x, "YData": y, **(
            {} if z is None else {"ZData": z})})

    def f_clearpoints(self, h):
        self.f_set(h, "XData", np.array([np.nan]), "YData",
                   np.array([np.nan]))

    @_nargout
    def f_getpoints(self, h, nargout=1):
        out = tuple(self.rt.field(h, k) for k in ("XData", "YData"))
        return out[0] if nargout <= 1 else out[:nargout]

    # ── what only changes the look ──────────────────────────────

    def f_daspect(self, ratio=None, *_):
        """``daspect([1 1 1])``: equal units. Other ratios are an error."""
        self._ratio(ratio, "daspect", "equal")

    def f_pbaspect(self, ratio=None, *_):
        self._ratio(ratio, "pbaspect", None)

    def _ratio(self, ratio, who: str, aspect):
        if ratio is None or isinstance(ratio, str):
            return
        r = _flat(ratio)
        if r.size != 3 or r[0] != r[1]:
            raise MatlabError(f"{who}: Evans has equal units only, "
                              f"{who}([1 1 1]).")
        if aspect:
            self._axes(())[1].extra["aspect"] = aspect

    def _no_light(self, *_args):
        """Surfaces in Evans have no lights: accepted, and changes
        nothing."""

    f_light = f_lighting = f_camlight = f_material = _no_light

    def f_alpha(self, *args):
        """``alpha(0.5)``: how see-through the surfaces and patches are."""
        args, spec = self._axes(args)
        value = args[0] if args else 1.0
        if isinstance(value, str):
            raise MatlabError("alpha: give a number between 0 and 1.")
        for trace in spec.traces:
            if trace.style in ("surface", "mesh", "fill", "fill3", "image"):
                trace.props["alpha"] = float(_scalar_of(value))

    def f_histogram2(self, x, y, *args):
        """Counts of pairs, seen from above as coloured tiles."""
        numbers, _rest = _numbers(args)
        N, xe, ye = self.f_histcounts2(x, y, *numbers, nargout=3)
        xe, ye = _flat(xe), _flat(ye)
        self.f_imagesc((xe[:-1] + xe[1:]) / 2, (ye[:-1] + ye[1:]) / 2,
                       _as2d(N).T)
        self.rt.figures.current.extra["ydir"] = "normal"

    # ── pictures ────────────────────────────────────────────────

    def _picture(self, name):
        path = self.rt.locate(name)
        if not os.path.isfile(path):
            raise MatlabError(f'File "{_as_text(name)}" does not exist.',
                              "MATLAB:imagesci:imread:fileDoesNotExist")
        import matplotlib.image as mpimg
        try:
            from PIL import Image
        except ImportError:                              # pragma: no cover
            return mpimg.imread(path)
        try:
            with Image.open(path) as im:
                if im.mode in ("P", "CMYK", "YCbCr"):
                    im = im.convert("RGB")
                elif im.mode == "1":
                    return np.asarray(im)
                a = np.asarray(im)
        except OSError:
            raise MatlabError(f"Unable to read '{_as_text(name)}' as a "
                              f"picture.") from None
        return a

    @_nargout
    def f_imread(self, name, *_, nargout=1):
        """``A = imread('photo.png')``: rows by columns, by 3 for colour."""
        a = np.array(self._picture(name))
        if a.dtype.kind == "i":                           # 16-bit grey
            a = a.astype(np.uint16)
        if a.ndim == 3 and a.shape[2] in (2, 4):          # transparency
            alpha = a[:, :, -1]
            a = a[:, :, 0] if a.shape[2] == 2 else a[:, :, :3]
        else:
            alpha = np.zeros((0, 0))
        return a if nargout <= 1 else (a, np.zeros((0, 0)), alpha)[:nargout]

    def f_imwrite(self, A, name, *rest):
        """``imwrite(A, 'photo.png')``: numbers from 0 to 1, or uint8."""
        from PIL import Image
        if rest and isinstance(name, np.ndarray):
            raise MatlabError("imwrite: Evans writes grey and colour images, "
                              "not indexed ones with a map.")
        a = np.asarray(A)
        if a.dtype.kind == "f":
            a = np.floor(np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)
        path = self.rt.resolve(name)
        try:
            Image.fromarray(a).save(path)
        except (ValueError, OSError, TypeError) as exc:
            raise MatlabError(f"Unable to write '{_as_text(name)}': "
                              f"{exc}") from None

    def f_rgb2gray(self, A):
        """The brightness of a colour image: 0.2989 R + 0.5870 G +
        0.1140 B. A colour map, three columns, gives a grey one."""
        a = np.asarray(A)
        if a.ndim <= 2 and np.shape(_as2d(a))[1] == 3:
            grey = self.f_rgb2gray(_as2d(a)[:, None, :])
            return np.repeat(_as2d(grey).reshape(-1, 1), 3, axis=1)
        if a.ndim != 3 or a.shape[2] != 3:
            raise MatlabError("rgb2gray needs an M-by-N-by-3 image.")
        grey = a.astype(float) @ np.array(
            [0.298936021293776, 0.587043074451121, 0.114020904255103])
        if a.dtype.kind in "iu":
            return np.floor(grey + 0.5).astype(a.dtype)
        return _out(grey)

    f_im2gray = f_rgb2gray

    @_nargout
    def f_imcrop(self, A, rect=None, *rest, nargout=1):
        """``B = imcrop(A, [x y w h])``: the pixels whose centres are in the
        rectangle, which are ``w+1`` by ``h+1`` for whole numbers."""
        if rect is None or rest:
            raise MatlabError("imcrop: Evans needs the picture and the "
                              "rectangle, imcrop(A, [x y w h]).")
        a = np.asarray(A)
        a = _as2d(a) if a.ndim < 2 else a
        r = np.asarray(rect, float).reshape(-1)
        if r.size != 4:
            raise MatlabError("imcrop: the rectangle must be [x y w h].")
        top, left = _half_up(r[1]), _half_up(r[0])
        bottom, right = _half_up(r[1] + r[3]), _half_up(r[0] + r[2])
        out = a[max(top, 1) - 1:max(bottom, 0), max(left, 1) - 1:max(right, 0)]
        return out if nargout <= 1 else (out, r.reshape(1, -1))

    def f_imresize(self, A, size, *rest):
        """``B = imresize(A, scale)`` or ``imresize(A, [rows cols])``: by
        cubic interpolation, averaging over more pixels when shrinking."""
        a = np.asarray(A)
        a = _as2d(a) if a.ndim < 2 else a
        method = str(rest[0]).lower() if rest else "bicubic"
        if method not in _KERNELS or len(rest) > 1:
            raise MatlabError("imresize: the method must be 'nearest', "
                              "'bilinear' or 'bicubic'.")
        v = np.asarray(size, float).reshape(-1)
        if v.size == 1:
            scales = [float(v[0])] * 2
            shape = [int(np.ceil(v[0] * n)) for n in a.shape[:2]]
        elif v.size == 2:
            if np.isnan(v).all():
                raise MatlabError("imresize: give at least one length.")
            known = 0 if np.isnan(v[1]) else 1
            ratio = v[known] / a.shape[known]
            shape = [int(np.ceil(ratio * n if np.isnan(w) else w))
                     for w, n in zip(v, a.shape[:2], strict=True)]
            scales = [m / n for m, n in zip(shape, a.shape[:2], strict=True)]
        else:
            raise MatlabError("imresize: give a scale or [rows cols].")
        if min(shape) < 1 or not min(scales) > 0:
            raise MatlabError("imresize: the size must be positive.")
        out = a.astype(float)
        for axis in np.argsort(scales):
            out = _resample(out, int(axis), shape[axis], scales[axis], method)
        if a.dtype == bool:
            return out > 0.5
        if a.dtype.kind in "iu":
            ends = np.iinfo(a.dtype)
            return np.clip(np.floor(out + 0.5), ends.min,
                           ends.max).astype(a.dtype)
        return _out(out)

    def f_viscircles(self, *args):
        """``viscircles([x y], r)``: circles over the picture or plot."""
        args, _ = self._target(args)
        if len(args) < 2:
            raise MatlabError("viscircles needs the centres and the radii.")
        centres = _as2d(np.asarray(args[0], float))
        radii = np.broadcast_to(np.asarray(args[1], float).reshape(-1),
                                (centres.shape[0],))
        look = {"color": "r", "linewidth": 2.0}
        for key, value in zip(args[2::2], args[3::2], strict=False):
            name = str(key).lower()
            if name != "enhancevisibility":
                look[{"edgecolor": "color"}.get(name, name)] = value
        t = np.linspace(0, 2 * np.pi, 181)
        options = [v for pair in look.items() for v in pair]
        for (x, y), r in zip(centres[:, :2], radii, strict=True):
            self.f_line(x + r * np.cos(t), y + r * np.sin(t), *options)

    def f_graythresh(self, A):
        """Otsu's threshold, from 0 to 1, between dark and bright pixels."""
        a = np.asarray(A)
        grey = np.asarray(self.f_im2double(a), float)
        p = np.bincount(np.floor(np.clip(grey, 0, 1).reshape(-1) * 255
                                 + 0.5).astype(int), minlength=256) \
            / max(grey.size, 1)
        weight, mean = np.cumsum(p), np.cumsum(p * np.arange(1, 257))
        with np.errstate(divide="ignore", invalid="ignore"):
            between = (mean[-1] * weight - mean) ** 2 / (weight * (1 - weight))
        between[~np.isfinite(between)] = -np.inf
        if not np.isfinite(between.max()):
            return 0.0
        return float(np.mean(np.nonzero(between == between.max())[0])) / 255

    def f_imbinarize(self, A, level=None, *rest):
        """``BW = imbinarize(A, level)``: true above the level, which is
        ``graythresh(A)`` when it is not given."""
        if isinstance(level, str) or rest:
            raise MatlabError("imbinarize: Evans has a single level, not the "
                              "'adaptive' method.")
        a = np.asarray(A)
        if a.ndim > 2:
            raise MatlabError("imbinarize needs a grey image; use im2gray.")
        level = self.f_graythresh(a) if level is None else level
        return np.asarray(self.f_im2double(a)) > np.asarray(level, float)

    def f_im2double(self, A):
        a = np.asarray(A)
        if a.dtype.kind in "iu":
            return _out(a.astype(float) / np.iinfo(a.dtype).max)
        return _out(a.astype(float))


def _zero_curves(X, Y, Z) -> np.ndarray:
    """The curves where ``Z`` is 0, one after another with NaN between."""
    from .lib_plot import _contour_matrix
    if not (np.nanmin(Z) <= 0 <= np.nanmax(Z)):
        return np.array([[np.nan], [np.nan]])
    M = np.asarray(_contour_matrix(X, Y, Z, np.array([0.0])), float)
    out, k = [], 0
    while M.ndim == 2 and k < M.shape[1]:
        n = int(M[1, k])
        out += [M[:, k + 1:k + 1 + n], np.full((2, 1), np.nan)]
        k += n + 1
    return np.hstack(out) if out else np.array([[np.nan], [np.nan]])


def _flow(x, y, u, v):
    """The grid vectors and components of a flow."""
    U, V = _as2d(np.asarray(u, float)), _as2d(np.asarray(v, float))
    X, Y = np.asarray(x, float), np.asarray(y, float)
    gx = X[0] if X.ndim == 2 and 1 not in X.shape else X.reshape(-1)
    gy = Y[:, 0] if Y.ndim == 2 and 1 not in Y.shape else Y.reshape(-1)
    if (gy.size, gx.size) != U.shape or U.shape != V.shape:
        raise MatlabError("The grid and the components must have the same "
                          "size.")
    return gx, gy, U, V


def _follow(gx, gy, U, V, x: float, y: float, way: int) -> np.ndarray:
    """One streamline from a point, by Runge-Kutta steps of a tenth of a
    grid cell."""
    from scipy.ndimage import map_coordinates
    sx, sy = np.ptp(gx) / (gx.size - 1), np.ptp(gy) / (gy.size - 1)
    A, B = np.nan_to_num(U) / sx, np.nan_to_num(V) / sy
    cols, rows = np.arange(gx.size), np.arange(gy.size)

    def speed(p):
        if not (0 <= p[0] <= gx.size - 1 and 0 <= p[1] <= gy.size - 1):
            return None
        at = [[p[1]], [p[0]]]
        d = np.array([map_coordinates(A, at, order=1)[0],
                      map_coordinates(B, at, order=1)[0]])
        n = np.hypot(*d)
        return None if n < 1e-12 else way * d / n
    p = np.array([np.interp(x, gx, cols), np.interp(y, gy, rows)])
    path = [p]
    first = p
    for k in range(4000):
        a = speed(p)
        b = None if a is None else speed(p + 0.05 * a)
        if b is None:
            break
        p = p + 0.1 * b
        if not (0 <= p[0] <= gx.size - 1 and 0 <= p[1] <= gy.size - 1):
            break
        path.append(p)
        if k > 20 and np.hypot(*(p - first)) < 0.08:        # closed
            path.append(first)
            break
    q = np.array(path)
    return np.column_stack([np.interp(q[:, 0], cols, gx),
                            np.interp(q[:, 1], rows, gy)])
