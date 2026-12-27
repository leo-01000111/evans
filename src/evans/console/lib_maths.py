"""
Numbers.
========
Operators as functions (``and``, ``or``, ``not``), finite differences
(``gradient``), 2-D transforms, matrices with a name (``toeplitz``,
``hilb``, ``blkdiag``), special functions, probability distributions,
moving statistics, waveforms, polygons and interpolants.

A mixin of :class:`.matlab_runtime._Library`, imported the way
:mod:`.lib_stats` explains. Most are a line or two over NumPy or SciPy;
what is written out is where MATLAB's convention differs from theirs.
"""

from __future__ import annotations

import math

import numpy as np

from ..numerics import round_half_away
from .lib_cells import _set_operation
from .lib_stats import _axis_of, _columns, _matrix, _out, _square, _window
from .matlab_runtime import (
    Cell,
    CharMatrix,
    MatlabError,
    Struct,
    _as2d,
    _is_sym,
    _nargout,
    _normalise,
    _numel,
    _restring_like,
    _scalar_of,
    _shape,
    too_many_inputs,
)


def _int(x, what: str) -> int:
    v = float(_scalar_of(x))
    if v != int(v):
        raise MatlabError(f"{what} must be a whole number.")
    return int(v)


def _flat(x) -> np.ndarray:
    """All the elements, column by column."""
    a = np.asarray(x)
    return (a.astype(float) if a.dtype.kind in "biu" else a).reshape(
        -1, order="F")


def _size(args) -> tuple[int, ...]:
    """The size arguments of a random function: ``m, n`` or ``[m n]``."""
    dims = [int(v) for a in args for v in np.asarray(a, float).reshape(-1)]
    return tuple(dims * 2 if len(dims) == 1 else dims)


class MathLibrary:
    """See the module's docstring."""

    # ── operators ───────────────────────────────────────────────

    def f_not(self, a):
        return self.rt.logical_not(a)

    def f_and(self, a, b, *more):
        for c in (b, *more):
            a = self.rt.logical_and(a, c)
        return a

    def f_or(self, a, b, *more):
        for c in (b, *more):
            a = self.rt.logical_or(a, c)
        return a

    def f_colon(self, a, b, c=None):
        """``colon(a, b)`` is ``a:b``; ``colon(a, d, b)`` is ``a:d:b``."""
        return self.rt.colon(a, 1.0, b) if c is None else self.rt.colon(a, b, c)

    def f_bsxfun(self, fun, a, b):
        return self.rt.call(fun, (a, b), nargout=1)

    # ── differences ─────────────────────────────────────────────

    @_nargout
    def f_gradient(self, F, *spacing, nargout=1):
        """
        ``[FX, FY] = gradient(F, hx, hy)``: central differences, one-sided
        at the ends. The first output runs along the columns (x).
        """
        A = _float(F, "gradient")
        vector = A.ndim == 2 and 1 in A.shape
        if vector:
            axes = [1 if A.shape[0] == 1 else 0]
        else:
            axes = [1, 0, *range(2, A.ndim)]
        if len(spacing) == 1:
            spacing = spacing * len(axes)
        elif not spacing:
            spacing = (1.0,) * len(axes)
        elif len(spacing) != len(axes):
            raise MatlabError("Invalid number of input arguments.")
        if nargout > len(axes):
            raise MatlabError("Too many output arguments.")
        out = []
        for axis, h in list(zip(axes, spacing, strict=True))[:max(nargout,
                                                                  1)]:
            n = A.shape[axis]
            at = np.asarray(h, float).reshape(-1)
            if at.size == 1:
                at = at[0] * np.arange(n)
            elif at.size != n:
                raise MatlabError("Spacing values must be scalars or "
                                  "vectors whose lengths match the size of "
                                  "the data.")
            M = np.moveaxis(A, axis, 0)
            D = np.zeros(M.shape, M.dtype)
            if n > 1:
                tail = (1,) * (M.ndim - 1)
                D[0] = (M[1] - M[0]) / (at[1] - at[0])
                D[-1] = (M[-1] - M[-2]) / (at[-1] - at[-2])
                D[1:-1] = (M[2:] - M[:-2]) / (at[2:] - at[:-2]).reshape(
                    -1, *tail)
            out.append(_out(np.moveaxis(D, 0, axis)))
        return out[0] if nargout <= 1 else tuple(out)

    # ── transforms ──────────────────────────────────────────────

    def f_fft2(self, x, m=None, n=None):
        return _spectrum(np.fft.fft2, x, m, n)

    def f_ifft2(self, x, *args):
        """``ifft2(Y)``, ``ifft2(Y, m, n)``, with ``'symmetric'``."""
        flags = [a.lower() for a in args if isinstance(a, str)]
        out = _spectrum(np.fft.ifft2, x, *(
            a for a in args if not isinstance(a, str)))
        return _normalise(np.real(out)) if "symmetric" in flags else out

    def f_fftn(self, x):
        return _normalise(np.fft.fftn(_float(x, "fftn")))

    def f_ifftn(self, x):
        return _out(_real_when_symmetric(np.fft.ifftn(_float(x, "ifftn"))))

    def f_conv2(self, *args):
        """``conv2(A, B, shape)`` or ``conv2(u, v, A, shape)``."""
        from scipy.signal import convolve2d
        mode = "full"
        if args and isinstance(args[-1], str):
            mode, args = args[-1].lower(), args[:-1]
        if mode not in ("full", "same", "valid"):
            raise MatlabError("SHAPE must be 'full', 'same', or 'valid'.")
        if len(args) == 3:
            u, v, A = args
            B = np.outer(_flat(u), _flat(v))
        elif len(args) == 2:
            A, B = args
        else:
            raise MatlabError("conv2 needs two matrices.")
        A, B = _float(A, "conv2"), _float(B, "conv2")
        if mode == "valid" and any(b > a for a, b in
                                   zip(A.shape, B.shape, strict=True)):
            return np.zeros([max(a - max(0, b - 1), 0) for a, b in
                             zip(A.shape, B.shape, strict=True)])
        out = convolve2d(A, B)
        if mode == "same":
            r, c = B.shape[0] // 2, B.shape[1] // 2
            out = out[r:r + A.shape[0], c:c + A.shape[1]]
        elif mode == "valid":
            out = out[B.shape[0] - 1:A.shape[0], B.shape[1] - 1:A.shape[1]]
        return _out(out)

    def f_filter2(self, h, x, shape="same"):
        h = np.rot90(_float(h, "filter2"), 2)
        return self.f_conv2(x, h, shape)

    # ── matrices with a name ────────────────────────────────────

    def f_blkdiag(self, *blocks):
        from scipy.linalg import block_diag
        parts = [_as2d(np.asarray(b)) for b in blocks]
        return _normalise(block_diag(*parts).astype(
            np.result_type(*parts, float))) if parts else np.zeros((0, 0))

    def f_toeplitz(self, c, r=None):
        c = _flat(c)
        if r is None:                     # the first row; conjugated down
            r, c = c, np.conj(c)
            c[:1] = r[:1]
        r = _flat(r)
        if c.size and r.size and c[0] != r[0]:
            print("Warning: toeplitz: the column and the row start with "
                  "different values; the column's is used.")
        from scipy.linalg import toeplitz
        return _out(toeplitz(c, r))

    def f_hankel(self, c, r=None):
        c = _flat(c)
        r = np.zeros(c.size) if r is None else _flat(r)
        if r.any() and c[-1] != r[0]:
            print("Warning: hankel: the column does not end with the value "
                  "the row starts with; the column's is used.")
        from scipy.linalg import hankel
        return _out(hankel(c, r))

    def f_hilb(self, n):
        i = np.arange(1.0, _int(n, "N") + 1)
        return _out(1 / (i[:, None] + i - 1))

    def f_invhilb(self, n):
        from scipy.linalg import invhilbert
        return _out(np.asarray(invhilbert(_int(n, "N")), float))

    def f_vander(self, v):
        return _out(np.vander(_flat(v)))

    def f_pascal(self, n):
        n = _int(n, "N")
        return _out(np.array([[float(math.comb(i + j, i)) for j in range(n)]
                              for i in range(n)]).reshape(n, n))

    def f_compan(self, p):
        p = _flat(p)
        if p.size < 2:
            return np.zeros((0, 0))
        A = np.diag(np.ones(p.size - 2, p.dtype), -1)
        A[0] = -p[1:] / p[0]
        return _out(A)

    def f_hadamard(self, n):
        n = _int(n, "N")
        if n not in (1, 2) and n % 4 or n < 1:
            raise MatlabError("n must be an integer and n, n/12 or n/20 "
                              "must be a power of 2.")
        if n & (n - 1):
            raise MatlabError("hadamard: Evans makes orders that are a "
                              "power of 2 only.")
        from scipy.linalg import hadamard
        return _out(hadamard(n).astype(float))

    def f_wilkinson(self, n):
        n = _int(n, "N")
        off = np.ones(n - 1)
        return _out(np.diag(np.abs(np.arange(n) - (n - 1) / 2))
                    + np.diag(off, 1) + np.diag(off, -1))

    def f_perms(self, v):
        """Every order of ``v``, one a row, the last first."""
        from itertools import permutations
        items = _flat(v)
        rows = [items[list(p)] for p in
                permutations(range(items.size))][::-1]
        return _out(np.array(rows).reshape(-1, items.size))

    # ── factorisations and equations ────────────────────────────

    @_nargout
    def f_schur(self, A, kind=None, nargout=1):
        """``[U, T] = schur(A)``; ``schur(A, 'complex')`` is triangular."""
        from scipy.linalg import schur
        A = _square(A, "schur")
        output = "complex" if np.iscomplexobj(A) or str(
            kind).lower() == "complex" else "real"
        T, U = schur(A, output=output)
        return (_normalise(U), _normalise(T)) if nargout >= 2 \
            else _normalise(T)

    @_nargout
    def f_hess(self, A, nargout=1):
        from scipy.linalg import hessenberg
        H, P = hessenberg(_square(A, "hess"), calc_q=True)
        return (_normalise(P), _normalise(H)) if nargout >= 2 \
            else _normalise(H)

    def f_sylvester(self, A, B, C):
        from scipy.linalg import solve_sylvester
        return _out(solve_sylvester(_square(A, "sylvester"),
                                    _square(B, "sylvester"),
                                    _matrix(C, "sylvester")))

    def f_linsolve(self, A, B, options=None):
        """``linsolve(A, B)``; of the options, ``TRANSA`` changes ``A``."""
        if isinstance(options, Struct) and options.get("TRANSA"):
            A = np.conj(_as2d(A)).T
        return self.rt.mldivide(A, B)

    def f_lsqminnorm(self, A, B):
        return _out(np.linalg.pinv(_matrix(A)) @ _matrix(B))

    @_nargout
    def f_lsqnonneg(self, C, d, *_, nargout=1):
        from scipy.optimize import nnls
        x, r = nnls(_matrix(C), _flat(d).real)
        residual = _flat(d) - _matrix(C) @ x
        return (_normalise(x.reshape(-1, 1)), float(r) ** 2,
                _normalise(residual.reshape(-1, 1)))[:max(nargout, 1)] \
            if nargout > 1 else _normalise(x.reshape(-1, 1))

    def f_pagemtimes(self, X, *rest):
        """``pagemtimes(X, Y)``, ``pagemtimes(X, tX, Y, tY)``: the matrix
        product of each page."""
        if len(rest) == 3:
            tx, Y, ty = rest
            X, Y = _page_op(X, tx), _page_op(Y, ty)
        elif len(rest) == 1:
            Y = rest[0]
        else:
            raise MatlabError("pagemtimes needs two arrays.")
        x, y = _pages(X), _pages(Y)
        if (1, 1) in (x.shape[-2:], y.shape[-2:]):      # a scalar per page
            return _from_pages(x * y)
        if x.shape[-1] != y.shape[-2]:
            raise MatlabError("Incorrect dimensions for matrix "
                              "multiplication.", "MATLAB:innerdim")
        return _from_pages(x @ y)

    def f_pagetranspose(self, X):
        return _page_op(X, "transpose")

    def f_pagectranspose(self, X):
        return _page_op(X, "ctranspose")

    def f_pagemldivide(self, A, B):
        """``pagemldivide(A, B)``: ``A\\B`` page by page."""
        a, b = _pages(A), _pages(B)
        if a.shape[-2] != b.shape[-2]:
            raise MatlabError("Matrix dimensions must agree.")
        if a.shape[-1] == a.shape[-2]:
            try:
                return _from_pages(np.linalg.solve(a, b))
            except np.linalg.LinAlgError:
                pass
        return _from_pages(np.linalg.pinv(a) @ b)

    def f_minmax(self, x):
        """``minmax(X)``: the least and the greatest of each row."""
        a = np.atleast_2d(np.asarray(x, float))
        return np.column_stack([a.min(axis=1), a.max(axis=1)])

    # ── counting and choosing ───────────────────────────────────

    def f_nextpow2(self, x):
        a = np.abs(np.asarray(x, float))
        with np.errstate(divide="ignore"):
            out = np.where(a > 0, np.ceil(np.log2(np.where(a > 0, a, 1))), 0)
        return _out(out)

    def f_issorted(self, x, *args):
        """``issorted(A)``, with a dimension and ``'descend'``."""
        words = [a.lower() for a in args if isinstance(a, str)]
        dims = [a for a in args if not isinstance(a, str)]
        if isinstance(x, Cell):
            return list(x) == sorted(x)
        A = _as2d(np.asarray(x))
        if "rows" in words:
            rows = [tuple(r) for r in A]
            return rows == sorted(rows)
        D = np.diff(A.astype(float), axis=_axis_of(x, dims[0] if dims
                                                   else None))
        if "descend" in words or "strictdescend" in words:
            D = -D
        return bool(np.all(D > 0 if any(w.startswith("strict")
                                        for w in words) else ~(D < 0)))

    @_nargout
    def f_maxk(self, x, k, dim=None, nargout=1):
        return self._few(x, k, dim, nargout, largest=True)

    @_nargout
    def f_mink(self, x, k, dim=None, nargout=1):
        return self._few(x, k, dim, nargout, largest=False)

    def _few(self, x, k, dim, nargout, largest: bool):
        A = _matrix(x)
        axis = _axis_of(x, dim)
        M = A if axis == 0 else A.T
        order = np.argsort(np.where(np.isnan(M), np.inf,
                                    -M if largest else M),
                           axis=0, kind="stable")[:_int(k, "K")]
        out = np.take_along_axis(M, order, 0)
        pair = [a if axis == 0 else a.T for a in (out, order + 1.0)]
        return _out(pair[0]) if nargout <= 1 else (_out(pair[0]),
                                                   _out(pair[1]))

    @_nargout
    def f_accumarray(self, subs, vals, *rest, nargout=1):
        """
        ``accumarray(subs, vals, sz, fun, fill)``: the values that share a
        subscript, added up (or handed to ``fun``).
        """
        if isinstance(subs, Cell):
            subs = np.column_stack([_flat(s) for s in subs])
        S = _as2d(np.asarray(subs, float))
        if S.shape[0] == 1 and S.shape[1] > 1 and _numel(vals) != 1:
            S = S.T
        if S.size and (S.min() < 1 or np.any(S != np.round(S))):
            raise MatlabError("First input SUBS must contain positive "
                              "integer subscripts.")
        S = S.astype(int) - 1
        v = np.broadcast_to(_flat(vals), (S.shape[0],)) if _numel(
            vals) == 1 else _flat(vals)
        if v.size != S.shape[0]:
            raise MatlabError("Second input VALS must be a vector with one "
                              "element for each row in SUBS, or a scalar.")
        sz = rest[0] if rest else None
        fun = rest[1] if len(rest) > 1 else None
        fill = rest[2] if len(rest) > 2 else None
        need = S.max(axis=0) + 1 if S.size else np.zeros(S.shape[1], int)
        if sz is not None and _numel(sz):
            shape = tuple(int(n) for n in _flat(sz))
            if len(shape) == 2 and S.shape[1] == 1 and 1 in shape:
                S = np.column_stack([S, 0 * S] if shape[1] == 1
                                    else [0 * S, S])
                need = S.max(axis=0) + 1
            if len(shape) != S.shape[1] or np.any(need > np.array(shape)):
                raise MatlabError("Third input SZ must be a full-sized "
                                  "vector with at least as many elements as "
                                  "SUBS needs.")
        else:
            shape = (int(need[0]), 1) if S.shape[1] == 1 \
                else tuple(int(n) for n in need)
            if S.shape[1] == 1:
                S = np.column_stack([S, 0 * S])
        start = 0.0 if fill is None or not _numel(fill) \
            else float(_scalar_of(fill))
        if fun is None or not callable(fun):
            out = np.zeros(shape, np.result_type(v, float))
            np.add.at(out, tuple(S.T), v)
            if start:
                hit = np.zeros(shape, bool)
                hit[tuple(S.T)] = True
                out[~hit] = start
            return _out(out)
        groups: dict = {}
        for key, value in zip(map(tuple, S), v, strict=True):
            groups.setdefault(key, []).append(value)
        got = {key: self.rt.call(fun, (_column(items),), nargout=1)
               for key, items in groups.items()}
        if any(isinstance(g, Cell) for g in got.values()):
            cells = np.empty(shape, object)
            for k in np.ndindex(shape):
                cells[k] = np.zeros((0, 0))
            for key, g in got.items():
                cells[key] = g[0]
            return Cell(list(cells.reshape(-1, order="F")), rows=shape[0])
        out = np.full(shape, start)
        for key, g in got.items():
            if _numel(g) != 1:
                raise MatlabError("The function must return a scalar for "
                                  "each group.")
            out[key] = float(_scalar_of(g))
        return _out(out)

    @_nargout
    def f_histc(self, x, edges, dim=None, nargout=1):
        """Counts between edges; the last bin counts ``x == edges(end)``."""
        e = _flat(edges).real
        A = _matrix(x)
        axis = _axis_of(x, dim)
        M = A if axis == 0 else A.T
        bins = np.searchsorted(e, M, side="right")
        bins[(M > e[-1]) | np.isnan(M)] = 0
        N = np.array([[np.count_nonzero(bins[:, j] == k + 1)
                       for j in range(M.shape[1])] for k in range(e.size)],
                     float)
        if axis == 1:
            N, bins = N.T, bins.T
        return _out(N) if nargout <= 1 else (_out(N),
                                             _out(bins.astype(float)))

    def f_mat2cell(self, A, *dims):
        """``mat2cell(A, [2 1], [1 1])``: a matrix cut into blocks."""
        r, c = _shape(A)
        rows = [int(v) for v in _flat(dims[0])] if dims else [r]
        cols = [int(v) for v in _flat(dims[1])] if len(dims) > 1 else [c]
        if sum(rows) != r or sum(cols) != c:
            raise MatlabError("Input arguments, D1 through D2, must sum to "
                              "each dimension of the input matrix size, "
                              f"[{r} {c}].")
        r0, c0 = np.cumsum([0, *rows]), np.cumsum([0, *cols])
        out = []
        for j in range(len(cols)):
            for i in range(len(rows)):
                out.append(self.rt.index(A, (
                    np.arange(r0[i] + 1.0, r0[i + 1] + 1),
                    np.arange(c0[j] + 1.0, c0[j + 1] + 1))))
        return Cell(out, rows=len(rows))

    @_nargout
    def f_setxor(self, a, b, *options, nargout=1):
        return _restring_like(_set_operation("setxor", a, b, options, nargout),
                              a, b)

    @_nargout
    def f_ismembertol(self, a, b, tol=1e-12, *options, nargout=1):
        if options:
            raise MatlabError("ismembertol: Evans does not support its "
                              "options.")
        A, B = _as2d(np.asarray(a, float)), _flat(b).real
        scale = max([0.0, *np.abs(np.concatenate([A.reshape(-1), B]))])
        near = np.abs(A[..., None] - B) <= float(_scalar_of(tol)) * scale
        tf = near.any(axis=2) if B.size else np.zeros(A.shape, bool)
        if nargout <= 1:
            return bool(tf.flat[0]) if tf.size == 1 else _normalise(tf)
        where = np.where(tf, near.argmax(axis=2) + 1.0, 0.0) if B.size \
            else np.zeros(A.shape)
        return _normalise(tf), _out(where)

    # ── special functions ───────────────────────────────────────

    def _bessel(self, name: str, nu, z, scale):
        from scipy import special
        scaled = bool(_scalar_of(scale)) if _numel(scale) else False
        fn = getattr(special, {"j": "jv", "y": "yv", "i": "iv", "k": "kv"}[
            name] + ("e" if scaled else ""))
        z = np.asarray(z)
        nu, z2 = np.asarray(nu, float), z
        if nu.size > 1 and z.size > 1 and nu.ndim == 1 and z.ndim == 2 \
                and z.shape[1] == 1:
            z2 = z                                      # a table: z down
        z2 = z2.astype(complex) if np.iscomplexobj(z2) or np.any(
            np.asarray(z2, float) < 0) else z2.astype(float)
        out = fn(nu, z2)
        return _out(np.where(np.abs(np.imag(out)) > 0, out, np.real(out))
                    if np.iscomplexobj(out) and np.any(np.imag(out))
                    else np.real(out))

    def f_besselj(self, nu, z, scale=0):
        return self._bessel("j", nu, z, scale)

    def f_bessely(self, nu, z, scale=0):
        return self._bessel("y", nu, z, scale)

    def f_besseli(self, nu, z, scale=0):
        return self._bessel("i", nu, z, scale)

    def f_besselk(self, nu, z, scale=0):
        return self._bessel("k", nu, z, scale)

    def f_besselh(self, nu, k, z=None):
        """``besselh(nu, z)``, ``besselh(nu, k, z)``: Hankel functions."""
        from scipy import special
        if z is None:
            k, z = 1, k
        fn = special.hankel1 if _int(k, "K") == 1 else special.hankel2
        return _out(fn(np.asarray(nu, float), np.asarray(z)))

    def f_airy(self, k, z=None):
        from scipy import special
        if z is None:
            k, z = 0, k
        return _out(special.airy(np.asarray(z))[_int(k, "K")])

    def f_legendre(self, n, x, norm="unnorm"):
        """The associated Legendre functions of order 0 to ``n``, a row
        each, with the Condon-Shortley phase."""
        from scipy.special import lpmv
        n = _int(n, "N")
        X = _flat(x).real
        if np.any(np.abs(X) > 1):
            raise MatlabError("X must be real and in the range (-1,1)")
        P = np.array([lpmv(m, n, X) for m in range(n + 1)])
        kind = str(norm).lower()
        m = np.arange(n + 1)
        ratio = np.array([math.factorial(n - k) / math.factorial(n + k)
                          for k in m])
        if kind == "sch":
            P *= (np.where(m, (-1.0) ** m * np.sqrt(2 * ratio), 1.0)
                  )[:, None]
        elif kind == "norm":
            P *= ((-1.0) ** m * np.sqrt((n + 0.5) * ratio))[:, None]
        elif kind != "unnorm":
            raise MatlabError("Normalization must be 'unnorm', 'sch' or "
                              "'norm'.")
        return _out(P)

    @_nargout
    def f_ellipke(self, m, *_, nargout=1):
        from scipy.special import ellipe, ellipk
        M = np.asarray(m, float)
        if np.any((M < 0) | (M > 1)):
            raise MatlabError("Input arguments must be in the range [0,1].")
        return _out(ellipk(M)) if nargout <= 1 else (_out(ellipk(M)),
                                                     _out(ellipe(M)))

    def f_expint(self, x):
        from scipy.special import exp1
        a = np.asarray(x)
        if np.any(np.real(a) < 0) or np.iscomplexobj(a):
            # MATLAB's branch on the negative axis lies below the cut.
            return _out(np.where(np.imag(a) == 0,
                                 exp1(np.real(a) + 0j).real
                                 - 1j * np.pi * (np.real(a) < 0),
                                 exp1(a + 0j)))
        return _out(exp1(a.astype(float)))

    def f_psi(self, k, x=None):
        from scipy.special import polygamma, psi
        if x is None:
            return _out(psi(np.asarray(k, float)))
        return _out(polygamma(np.asarray(k, int), np.asarray(x, float)))

    def f_gammainc(self, x, a, tail="lower"):
        from scipy.special import gammainc, gammaincc
        return _out({"lower": gammainc, "upper": gammaincc}[_tail(tail)](
            np.asarray(a, float), np.asarray(x, float)))

    def f_betainc(self, x, z, w, tail="lower"):
        from scipy.special import betainc
        x, z, w = (np.asarray(v, float) for v in (x, z, w))
        return _out(betainc(z, w, x) if _tail(tail) == "lower"
                    else betainc(w, z, 1 - x))

    def f_integral3(self, fun, x0, x1, y0, y1, z0, z1, *_options):
        """``integral3(f, xmin, xmax, ymin, ymax, zmin, zmax)``: limits of
        ``y`` may depend on ``x``, those of ``z`` on ``x`` and ``y``."""
        from scipy.integrate import tplquad

        def value(f, *at):
            return float(_scalar_of(self.rt.call(f, at, nargout=1))) \
                if callable(f) else float(_scalar_of(f))
        total, _err = tplquad(
            lambda z, y, x: value(fun, x, y, z), value(x0), value(x1),
            lambda x: value(y0, x), lambda x: value(y1, x),
            lambda x, y: value(z0, x, y), lambda x, y: value(z1, x, y))
        return total

    def f_dblquad(self, fun, x0, x1, y0, y1, *_):
        return self.f_integral2(fun, x0, x1, y0, y1)

    # ── moving statistics ───────────────────────────────────────

    def _moved(self, name: str, fn, x, args):
        k, rest = args[0], list(args[1:])
        omit = False
        words = [a.lower() for a in rest if isinstance(a, str)]
        if words:
            omit = words.pop() in ("omitnan", "omitmissing")
            if words or str(rest[-1]).lower() not in (
                    "omitnan", "omitmissing", "includenan",
                    "includemissing"):
                raise MatlabError(f"{name}: Evans supports only the "
                                  f"'omitnan' and 'includenan' options.")
            rest.pop()
        before, after = _window(k, name)
        A = _matrix(x)
        axis = _axis_of(x, rest[0] if rest else None)
        M = A if axis == 0 else A.T
        out = np.empty(M.shape)
        for i in range(M.shape[0]):
            for j in range(M.shape[1]):
                part = M[max(i - before, 0):i + after + 1, j]
                if omit:
                    part = part[~np.isnan(part)]
                out[i, j] = fn(part) if part.size else np.nan
        return _out(out if axis == 0 else out.T)

    def f_movsum(self, x, *args):
        return self._moved("movsum", np.sum, x, args)

    def f_movmax(self, x, *args):
        return self._moved("movmax", _keep_nan(np.nanmax), x, args)

    def f_movmin(self, x, *args):
        return self._moved("movmin", _keep_nan(np.nanmin), x, args)

    def f_movprod(self, x, *args):
        return self._moved("movprod", np.prod, x, args)

    def f_movvar(self, x, k, w=0, *args):
        n0 = 1 if _numel(w) == 0 or not _scalar_of(w) else 0
        return self._moved("movvar", lambda p: float(np.var(
            p, ddof=n0 if p.size > 1 else 0)), x, (k, *args))

    def f_movstd(self, x, k, w=0, *args):
        return _out(np.sqrt(self.f_movvar(x, k, w, *args)))

    def f_zscore(self, x, flag=0, dim=None):
        A = _matrix(x)
        axis = _axis_of(x, dim)
        n0 = 0 if _numel(flag) and _scalar_of(flag) else 1
        s = A.std(axis=axis, ddof=min(n0, max(A.shape[axis] - 1, 0)),
                  keepdims=True)
        return _out((A - A.mean(axis=axis, keepdims=True))
                    / np.where(s == 0, 1, s))

    def f_iqr(self, x, dim=None):
        q = self.f_quantile
        return _columns(lambda c: float(q(c, 0.75) - q(c, 0.25)), x, dim)

    def f_mad(self, x, flag=0, dim=None):
        """The mean (or with ``flag`` 1 the median) absolute deviation."""
        mid = np.median if _numel(flag) and _scalar_of(flag) else np.mean
        return _columns(lambda c: float(mid(np.abs(c - mid(c)))), x, dim)

    # ── distributions ───────────────────────────────────────────

    def f_mvnpdf(self, X, mu=None, sigma=None):
        from scipy.stats import multivariate_normal
        X = _matrix(X)
        d = X.shape[1]
        mean = np.zeros(d) if mu is None or not _numel(mu) \
            else np.broadcast_to(_flat(mu), (d,))
        cov = np.eye(d) if sigma is None else _matrix(sigma)
        if cov.shape[0] == 1 and d > 1:
            cov = np.diag(cov[0])
        out = multivariate_normal(mean, cov).pdf(X)
        return _out(np.asarray(out).reshape(-1, 1))

    def f_mvnrnd(self, mu, sigma, n=1):
        S = _matrix(sigma)
        mean = _flat(mu).real
        if S.shape[0] == 1 and mean.size > 1:
            S = np.diag(S[0])
        vals, vecs = np.linalg.eigh(S)
        if vals.min() < -1e-9 * max(vals.max(), 1e-300):
            raise MatlabError("SIGMA must be a symmetric positive "
                              "semi-definite matrix.")
        Z = np.random.randn(_int(n, "N"), mean.size)
        return _out(mean + (Z * np.sqrt(np.maximum(vals, 0))) @ vecs.T)

    @_nargout
    def f_normfit(self, x, nargout=1):
        A = _matrix(x)
        A = A.T if A.shape[0] == 1 else A
        out = (_out(A.mean(axis=0, keepdims=True)),
               _out(A.std(axis=0, ddof=1, keepdims=True)))
        return out[0] if nargout <= 1 else out[:nargout]

    @_nargout
    def f_pca(self, X, nargout=1):
        """
        ``[coeff, score, latent, tsquared, explained, mu] = pca(X)``: each
        component's largest entry is positive, as in MATLAB.
        """
        A = _matrix(X)
        mu = A.mean(axis=0)
        U, s, Vt = np.linalg.svd(A - mu, full_matrices=False)
        n = max(A.shape[0] - 1, 1)
        keep = min(n, A.shape[1])
        U, s, V = U[:, :keep], s[:keep], Vt[:keep].T
        signs = np.sign(V[np.abs(V).argmax(axis=0), np.arange(keep)])
        V, U = V * signs, U * signs
        latent = s ** 2 / n
        rank = s > s[:1].max(initial=0) * max(A.shape) * np.finfo(float).eps
        tsq = (U[:, rank] ** 2).sum(axis=1) * n
        out = (_out(V), _out(U * s), _out(latent.reshape(-1, 1)),
               _out(tsq.reshape(-1, 1)),
               _out(100 * latent.reshape(-1, 1) / latent.sum()),
               _out(mu.reshape(1, -1)))
        return out[0] if nargout <= 1 else out[:nargout]

    # ── waveforms and filters ───────────────────────────────────

    def f_square(self, t, duty=50):
        from scipy.signal import square
        return _out(square(np.asarray(t, float),
                           float(_scalar_of(duty)) / 100))

    def f_sawtooth(self, t, width=1):
        from scipy.signal import sawtooth
        return _out(sawtooth(np.asarray(t, float), float(_scalar_of(width))))

    def f_sinc(self, x):
        return _out(np.sinc(np.asarray(x)))

    def f_rectpuls(self, t, w=1):
        t, w = np.asarray(t, float), float(_scalar_of(w))
        return _out(((t >= -w / 2) & (t < w / 2)).astype(float))

    def f_tripuls(self, t, w=1, skew=0):
        t, w = np.asarray(t, float), float(_scalar_of(w))
        peak = float(_scalar_of(skew)) * w / 2
        up = (t + w / 2) / (peak + w / 2) if peak > -w / 2 \
            else np.ones_like(t)
        down = (w / 2 - t) / (w / 2 - peak) if peak < w / 2 \
            else np.ones_like(t)
        return _out(np.where(np.abs(t) < w / 2, np.minimum(up, down), 0.0))

    def f_chirp(self, t, f0=0, t1=1, f1=100, method="linear", phi=0):
        from scipy.signal import chirp
        kind = str(method).lower()
        if kind not in ("linear", "quadratic", "logarithmic"):
            raise MatlabError(f"chirp: Evans does not support the method "
                              f"'{method}'.")
        return _out(chirp(np.asarray(t, float), float(_scalar_of(f0)),
                          float(_scalar_of(t1)), float(_scalar_of(f1)),
                          kind, float(_scalar_of(phi))))

    def f_unwrap(self, p, tol=None, dim=None):
        A = _matrix(p)
        cut = math.pi if tol is None or not _numel(tol) \
            else max(float(_scalar_of(tol)), math.pi)
        return _out(np.unwrap(A, discont=cut, axis=_axis_of(p, dim)))

    def f_hilbert(self, x, n=None):
        from scipy.signal import hilbert
        A = _matrix(x)
        return _out(hilbert(A.real, N=None if n is None else _int(n, "N"),
                            axis=_axis_of(x, None)))

    def f_downsample(self, x, n, phase=0):
        A = _matrix(x)
        k = slice(_int(phase, "PHASE"), None, _int(n, "N"))
        return _out(A[:, k] if A.shape[0] == 1 else A[k])

    def f_upsample(self, x, n, phase=0):
        A = _matrix(x)
        row = A.shape[0] == 1
        A = A.T if row else A
        n = _int(n, "N")
        out = np.zeros((A.shape[0] * n, A.shape[1]), A.dtype)
        out[_int(phase, "PHASE")::n] = A
        return _out(out.T if row else out)

    def f_medfilt1(self, x, n=3):
        """A running median; outside the signal counts as zeros."""
        A = _matrix(x)
        row = A.shape[0] == 1
        M = A.T if row else A
        n = _int(n, "N")
        before = n // 2 if n % 2 == 0 else (n - 1) // 2
        P = np.pad(M, ((before, n - 1 - before), (0, 0)))
        W = np.lib.stride_tricks.sliding_window_view(P, n, axis=0)
        out = np.median(W, axis=2)
        return _out(out.T if row else out)

    def f_peak2peak(self, x, dim=None):
        return _columns(lambda c: float(np.max(c) - np.min(c)), x, dim)

    @_nargout
    def f_tf2zp(self, b, a, nargout=1):
        z, p = np.roots(_flat(b)), np.roots(_flat(a))
        lead = _flat(b)[np.flatnonzero(_flat(b))[:1]]
        k = float(lead[0] / _flat(a)[0]) if lead.size else 0.0
        out = (_out(z.reshape(-1, 1)), _out(p.reshape(-1, 1)), k)
        return out[0] if nargout <= 1 else out[:nargout]

    @_nargout
    def f_zp2tf(self, z, p, k, nargout=1):
        den = np.atleast_1d(np.poly(_flat(p)))
        num = float(_scalar_of(k)) * np.atleast_1d(np.poly(_flat(z)))
        num = np.concatenate([np.zeros(max(den.size - num.size, 0)), num])
        out = (_out(num.reshape(1, -1)), _out(den.reshape(1, -1)))
        return out[0] if nargout <= 1 else out[:nargout]

    # ── geometry ────────────────────────────────────────────────

    def f_polyarea(self, x, y, dim=None):
        X, Y = _matrix(x), _matrix(y)
        if X.shape != Y.shape:
            X = X.reshape(Y.shape)
        axis = _axis_of(x, dim)
        area = np.sum(X * np.roll(Y, -1, axis) - np.roll(X, -1, axis) * Y,
                      axis=axis, keepdims=True) / 2
        return _out(np.abs(area))

    @_nargout
    def f_inpolygon(self, xq, yq, xv, yv, nargout=1):
        """``[in, on] = inpolygon(xq, yq, xv, yv)``: the edge counts as
        inside."""
        XQ, YQ = np.asarray(xq, float), np.asarray(yq, float)
        x, y = _flat(xv).real, _flat(yv).real
        inside = np.zeros(XQ.shape, bool)
        on = np.zeros(XQ.shape, bool)
        scale = max(np.ptp(x), np.ptp(y), 1e-300)
        for x0, y0, x1, y1 in zip(x, y, np.roll(x, -1), np.roll(y, -1),
                                  strict=True):
            if np.isnan([x0, y0, x1, y1]).any():
                continue
            cross = (x1 - x0) * (YQ - y0) - (y1 - y0) * (XQ - x0)
            along = (XQ - x0) * (x1 - x0) + (YQ - y0) * (y1 - y0)
            length2 = (x1 - x0) ** 2 + (y1 - y0) ** 2
            on |= (np.abs(cross) <= 1e-14 * scale * max(math.sqrt(length2),
                                                        1e-300)) \
                & (along >= 0) & (along <= length2)
            spans = (y0 > YQ) != (y1 > YQ)
            with np.errstate(divide="ignore", invalid="ignore"):
                inside ^= spans & (XQ < x0 + (YQ - y0) * (x1 - x0)
                                   / (y1 - y0 if y1 != y0 else np.nan))
        inside |= on

        def shaped(a):
            return bool(a) if a.ndim == 0 or a.size == 1 else _normalise(a)
        return shaped(inside) if nargout <= 1 else (shaped(inside),
                                                    shaped(on))

    @_nargout
    def f_convhull(self, x, y=None, nargout=1):
        from scipy.spatial import ConvexHull
        P = _matrix(x) if y is None else np.column_stack(
            [_flat(x).real, _flat(y).real])
        if P.shape[1] != 2:
            raise MatlabError("convhull: Evans works in the plane only.")
        try:
            hull = ConvexHull(P)
        except Exception:                       # QhullError  # noqa: BLE001
            raise MatlabError("Error computing the convex hull. The points "
                              "may be collinear.") from None
        k = np.append(hull.vertices, hull.vertices[0]) + 1.0
        k = _out(k.reshape(-1, 1))
        return k if nargout <= 1 else (k, float(hull.volume))

    def f_delaunay(self, x, y=None):
        from scipy.spatial import Delaunay, QhullError
        P = _matrix(x) if y is None else np.column_stack(
            [_flat(x).real, _flat(y).real])
        try:
            return _out(Delaunay(P).simplices + 1.0)
        except QhullError:
            raise MatlabError("Error computing the Delaunay triangulation. "
                              "The points may be coplanar or collinear."
                              ) from None

    def f_pdist2(self, X, Y, metric="euclidean"):
        from scipy.spatial.distance import cdist
        return _out(cdist(_matrix(X), _matrix(Y), _metric(metric)))

    def f_pdist(self, X, metric="euclidean"):
        from scipy.spatial.distance import pdist
        return _out(pdist(_matrix(X), _metric(metric)).reshape(1, -1))

    # ── interpolants ────────────────────────────────────────────

    def f_griddedInterpolant(self, *args):
        """
        ``F = griddedInterpolant(x, v, method, extrapolation)``, with a grid
        vector (or ``ndgrid`` array) per dimension: ``F(xq)`` interpolates.
        """
        words = [a.lower() for a in args if isinstance(a, str)]
        data = [a for a in args if not isinstance(a, str)]
        if not data:
            raise MatlabError("griddedInterpolant needs sample values.")
        V = np.asarray(data[-1], float)
        grids = data[:-1]
        if len(grids) == 1 and isinstance(grids[0], Cell):
            grids = list(grids[0])
        if V.ndim < 2 or 1 in V.shape and V.ndim == 2:
            V = V.reshape(-1)
        if len(grids) == 1 and V.ndim > 1 and _numel(grids[0]) == V.shape[0]:
            # One grid, several columns of values: each is interpolated.
            each = [self.f_griddedInterpolant(grids[0], V[:, k], *words)
                    for k in range(V.shape[1])]

            def columns(q):
                return _out(np.column_stack([
                    np.asarray(f(q), float).reshape(-1) for f in each]))
            return Interpolant("griddedInterpolant", columns, each[0].Method,
                               each[0].ExtrapolationMethod)
        if not grids:
            grids = [np.arange(1.0, n + 1) for n in V.shape]
        axes = []
        for k, g in enumerate(grids):
            g = np.asarray(g, float)
            if g.ndim == V.ndim and V.ndim > 1 and g.shape == V.shape:
                g = np.moveaxis(g, k, 0).reshape(g.shape[k], -1)[:, 0]
            axes.append(g.reshape(-1))
        if [a.size for a in axes] != list(V.shape):
            raise MatlabError("The grid vectors must match the size of the "
                              "sample values.")
        if any(np.any(np.diff(a) <= 0) for a in axes):
            raise MatlabError("The grid vectors must be strictly "
                              "monotonically increasing.")
        method = words[0] if words else "linear"
        outside = words[1] if len(words) > 1 else method
        if len(axes) == 1:
            def value(*q):
                x = q[0]
                if outside == "nearest":
                    x = np.clip(np.asarray(x, float), axes[0][0], axes[0][-1])
                return self.f_interp1(axes[0], V, x, method,
                                      *([math.nan] if outside == "none"
                                        else ["extrap"]))
        else:
            from scipy.interpolate import RegularGridInterpolator

            from .lib_optim import nearest_index
            if method not in ("linear", "nearest", "spline"):
                raise MatlabError(f"griddedInterpolant: in more than one "
                                  f"dimension Evans has the 'linear', "
                                  f"'nearest' and 'spline' methods, not "
                                  f"'{method}'.")
            kind = {"spline": "cubic"}.get(method, method)
            fit = RegularGridInterpolator(
                axes, V, method=kind, bounds_error=False,
                fill_value=math.nan if outside == "none" else None)

            if method == "nearest":
                grid = fit

                def fit(q):
                    q = np.asarray(q, float)
                    at = tuple(nearest_index(np.asarray(a, float), q[..., k])
                               for k, a in enumerate(axes))
                    return np.where(np.isnan(grid(q)), np.nan, V[at])

            def value(*q):
                if len(q) == 1 and isinstance(q[0], Cell):
                    q = np.meshgrid(*(np.asarray(v, float).reshape(-1)
                                      for v in q[0]), indexing="ij")
                elif len(q) == 1:
                    return _out(fit(_matrix(q[0])).reshape(-1, 1))
                q = np.broadcast_arrays(*(np.asarray(v, float) for v in q))
                return _out(fit(np.stack(q, axis=-1)))

            if outside == "nearest":
                inside = fit

                def fit(q):
                    return inside(np.clip(q, [a[0] for a in axes],
                                          [a[-1] for a in axes]))
        if outside not in (method, "nearest", "none"):
            raise MatlabError(f"griddedInterpolant: Evans extrapolates with "
                              f"the interpolation method, 'nearest' or "
                              f"'none', not '{outside}' after '{method}'.")
        return Interpolant("griddedInterpolant", value, method, outside)

    def f_scatteredInterpolant(self, *args):
        """``F = scatteredInterpolant(x, y, v, method, extrapolation)``."""
        words = [a.lower() for a in args if isinstance(a, str)]
        data = [a for a in args if not isinstance(a, str)]
        if len(data) == 2:
            P, v = _matrix(data[0]), _flat(data[1])
        elif len(data) in (3, 4):
            P = np.column_stack([_flat(a) for a in data[:-1]])
            v = _flat(data[-1])
        else:
            raise MatlabError("scatteredInterpolant needs the points and "
                              "their values.")
        method = words[0] if words else "linear"
        from scipy.interpolate import (
            LinearNDInterpolator,
            NearestNDInterpolator,
        )
        near = NearestNDInterpolator(P, v)
        if method == "nearest":
            fit = near
        elif method == "linear":
            fit = LinearNDInterpolator(P, v)
        else:
            raise MatlabError("scatteredInterpolant: Evans has the 'linear' "
                              "and 'nearest' methods.")
        outside = words[1] if len(words) > 1 else "linear"

        def value(*q):
            if len(q) == 1:
                q = _matrix(q[0]).T.reshape(P.shape[1], -1, 1)
            q = np.broadcast_arrays(*(np.asarray(a, float) for a in q))
            out = fit(*q)
            if outside == "nearest":
                out = np.where(np.isnan(out), near(*q), out)
            elif outside != "none" and np.any(
                    np.isnan(out) & ~np.isnan(sum(q))):
                raise MatlabError(
                    "scatteredInterpolant: some points lie outside the "
                    "samples, and Evans does not extrapolate linearly. Use "
                    "'nearest' or 'none' as the extrapolation method.")
            return _out(out)
        return Interpolant("scatteredInterpolant", value, method, outside)

    # ── piecewise polynomials and solutions ─────────────────────

    def f_mkpp(self, breaks, coefs, d=1):
        """``pp = mkpp(breaks, coefs)``: a row of coefficients a piece."""
        b = _flat(breaks).real
        d = _int(d, "D")
        pieces = b.size - 1
        C = np.asarray(coefs, float)
        C = _as2d(C).reshape(-1, order="F")
        if pieces < 1 or C.size % (pieces * d):
            raise MatlabError("The requested number of polynomial pieces "
                              "does not fit the number of coefficients.")
        order = C.size // (pieces * d)
        return Struct({"form": "pp", "breaks": _out(b.reshape(1, -1)),
                       "coefs": _out(C.reshape(pieces * d, order,
                                               order="F")),
                       "pieces": pieces, "order": order, "dim": d})

    @_nargout
    def f_unmkpp(self, pp, nargout=1):
        if not isinstance(pp, Struct) or pp.get("form") != "pp":
            raise MatlabError("The input array does not seem to describe a "
                              "pp function.")
        out = tuple(pp[k] for k in ("breaks", "coefs", "pieces", "order",
                                    "dim"))
        return out[0] if nargout <= 1 else out[:nargout]

    def f_deval(self, sol, x, idx=None):
        """``deval(sol, x)``: a solver's solution between its steps."""
        from scipy.interpolate import CubicSpline
        if not isinstance(sol, Struct):
            sol, x = x, sol
        t = _flat(sol["x"]).real
        Y = _as2d(np.asarray(sol["y"]))
        q = _flat(x).real
        lo, hi = min(t[0], t[-1]), max(t[0], t[-1])
        if np.any((q < lo) | (q > hi)):
            raise MatlabError("Attempting to evaluate the solution outside "
                              f"the interval [{lo:e}, {hi:e}] where it is "
                              "defined.")
        order = np.argsort(t)
        t, keep = np.unique(t[order], return_index=True)
        out = CubicSpline(t, Y[:, order][:, keep].T)(q).T
        if idx is not None:
            out = out[_flat(idx).astype(int) - 1]
        return _out(out)

    @_nargout
    def f_ode113(self, f, tspan, y0, options=None, *params, nargout=1):
        return self._ode("ode113", "DOP853", 1, f, tspan, y0, options,
                         nargout, params)

    def f_bvpinit(self, x, guess, params=None):
        """``solinit = bvpinit(x, yinit)``: a first guess for ``bvp4c``."""
        t = _flat(x).real
        if callable(guess):
            cols = [_flat(self.rt.call(guess, (float(v),), nargout=1))
                    for v in t]
            Y = np.array(cols).T
        else:
            Y = np.repeat(_flat(guess).reshape(-1, 1), t.size, axis=1)
        out = Struct({"solver": "bvpinit", "x": _out(t.reshape(1, -1)),
                      "y": _out(Y)})
        if params is not None:
            out["parameters"] = params
        return out

    def f_bvp4c(self, ode, bc, init, options=None):
        """``sol = bvp4c(odefun, bcfun, solinit)``."""
        from scipy.integrate import solve_bvp
        t = _flat(init["x"]).real
        Y = _as2d(np.asarray(init["y"], float))
        p0 = _flat(init["parameters"]).real if "parameters" in init else None
        extra = (lambda p: ()) if p0 is None else (
            lambda p: (_column(p),))

        def column(y):
            return _column(np.array(y))

        def rhs(x, y, p=None):
            return np.array([_flat(self.rt.call(
                ode, (float(x[k]), column(y[:, k]), *extra(p)),
                nargout=1)).real for k in range(x.size)]).T

        def ends(ya, yb, p=None):
            return _flat(self.rt.call(bc, (column(ya), column(yb),
                                           *extra(p)), nargout=1)).real
        tol = float(_scalar_of(self._option(options, "RelTol", 1e-3)))
        got = solve_bvp(rhs, ends, t, Y, p=p0, tol=tol, max_nodes=10000)
        if got.status != 0:
            raise MatlabError("Unable to solve the collocation equations -- "
                              "a singular Jacobian encountered." if
                              got.status == 2 else "Unable to meet the "
                              "tolerance without using more than 10000 mesh "
                              "points.")
        out = Struct({"solver": "bvp4c", "x": _out(got.x.reshape(1, -1)),
                      "y": _out(got.y), "yp": _out(got.yp)})
        if p0 is not None:
            out["parameters"] = _column(got.p)
        return out

    f_bvp5c = f_bvp4c

    def f_bvpset(self, *pairs):
        return self.f_odeset(*pairs)

    # ── what a matrix is ────────────────────────────────────────

    def f_rref(self, A, tol=None):
        """The reduced row echelon form, by partial pivoting."""
        A = _matrix(A).astype(
            complex if np.iscomplexobj(A) else float).copy()
        m, n = A.shape
        cut = float(_scalar_of(tol)) if tol is not None else (
            max(m, n) * np.finfo(float).eps
            * np.abs(A).sum(axis=1).max(initial=0))
        i = 0
        for j in range(n):
            if i == m:
                break
            k = i + int(np.abs(A[i:, j]).argmax())
            if abs(A[k, j]) <= cut:
                A[i:, j] = 0
                continue
            A[[i, k], j:] = A[[k, i], j:]
            A[i, j:] = A[i, j:] / A[i, j]
            for r in range(m):
                if r != i:
                    A[r, j:] = A[r, j:] - A[r, j] * A[i, j:]
            i += 1
        return _out(A)

    def f_issymmetric(self, A, skew=None):
        if skew is not None:
            if str(skew).lower() not in ("skew", "nonskew"):
                raise MatlabError("issymmetric: the second input is 'skew' or "
                                  "'nonskew'.")
            if str(skew).lower() == "skew":
                A = _dense(A)
                return bool(A.shape[0] == A.shape[1] and np.array_equal(
                    A, -A.T))
        A = _dense(A)
        return bool(A.shape[0] == A.shape[1] and np.array_equal(A, A.T))

    def f_ishermitian(self, A, skew=None):
        if skew is not None:
            if str(skew).lower() not in ("skew", "nonskew"):
                raise MatlabError("ishermitian: the second input is 'skew' or "
                                  "'nonskew'.")
            if str(skew).lower() == "skew":
                A = _dense(A)
                return bool(A.shape[0] == A.shape[1] and np.array_equal(
                    A, -np.conj(A.T)))
        A = _dense(A)
        return bool(A.shape[0] == A.shape[1]
                    and np.array_equal(A, np.conj(A.T)))

    def f_isdiag(self, A):
        A = _dense(A)
        return not np.any(A - np.diag(np.diag(A), 0)) if A.shape[0] == \
            A.shape[1] else not np.any(np.where(np.eye(*A.shape), 0, A))

    def f_isbanded(self, A, lower, upper):
        if _is_sym(A):
            raise MatlabError("isbanded of a symbolic value isn't supported in "
                              "Evans yet; use double() first.")
        i, j = np.nonzero(_dense(A))
        return bool(np.all(i - j <= _scalar_of(lower))
                    and np.all(j - i <= _scalar_of(upper)))

    def f_del2(self, U, *spacing):
        """
        A quarter of the Laplacian (a half for a vector). ``del2(U, h)`` or
        ``del2(U, hx, hy, ...)``, each a spacing or the points' coordinates.
        """
        A = _float(U, "del2")
        vector = A.ndim == 2 and 1 in A.shape
        if len(spacing) not in (0, 1, 1 if vector else A.ndim):
            raise MatlabError("del2: give one spacing, or one per dimension.",
                              "MATLAB:minrhs")
        gaps = list(spacing) * (A.ndim if len(spacing) == 1 else 1)
        if len(spacing) > 1:                   # x runs along the columns
            gaps[:2] = gaps[1::-1]
        gaps = gaps or [1.0] * A.ndim
        total = np.zeros(A.shape, A.dtype)
        axes = [k for k in range(A.ndim) if A.shape[k] > 1]
        for axis in axes:
            M = np.moveaxis(A, axis, 0)
            D = np.zeros(M.shape, A.dtype)
            at = _flat(gaps[axis]).astype(float)
            if at.size == 1:
                at = at[0] * np.arange(M.shape[0])
            if at.size != M.shape[0]:
                raise MatlabError("del2: a vector of coordinates needs one "
                                  "per point along its dimension.")
            if M.shape[0] >= 3:
                w = np.diff(at).reshape(-1, *[1] * (M.ndim - 1))
                D[1:-1] = 2 * ((M[2:] - M[1:-1]) / w[1:]
                               - (M[1:-1] - M[:-2]) / w[:-1]) / (
                                   w[1:] + w[:-1])
                # The ends are extended in a straight line.
                D[0] = 2 * D[1] - D[2] if M.shape[0] > 3 else D[1]
                D[-1] = 2 * D[-2] - D[-3] if M.shape[0] > 3 else D[1]
            total += np.moveaxis(D, 0, axis)
        return _out(total / (4 if vector else 2 * max(len(axes), 1)))

    def f_uniquetol(self, a, tol=1e-12):
        x = np.sort(_flat(a).real)
        if not x.size:
            return a
        gap = float(_scalar_of(tol)) * np.abs(x).max()
        keep = [x[0]]
        for v in x[1:]:
            if v - keep[-1] > gap:
                keep.append(v)
        out = np.array(keep)
        return _out(out.reshape(1, -1) if _shape(a)[0] == 1
                    else out.reshape(-1, 1))

    def f_discretize(self, x, edges, *args):
        """The number of the bin each value falls in; NaN outside."""
        if args and not isinstance(args[0], str) or _numel(edges) == 1:
            raise MatlabError("discretize: give the bin edges; Evans "
                              "returns bin numbers only.")
        right = any(str(a).lower() == "right" for a in args)
        e = _flat(edges).real
        A = np.asarray(x, float)
        k = np.searchsorted(e, A, side="left" if right else "right"
                            ).astype(float)
        k[() if k.ndim == 0 else A == (e[0] if right else e[-1])] = \
            (1 if right else e.size - 1) if k.ndim or A == (
                e[0] if right else e[-1]) else k
        return _out(np.where((A >= e[0]) & (A <= e[-1]), k, np.nan))

    def f_shiftdim(self, x, n=None):
        A = _whole(x)
        if n is None:
            n = next((k for k, s in enumerate(A.shape) if s != 1), 0)
        n = _int(n, "N")
        if n < 0:
            return _trim(A.reshape((1,) * -n + A.shape))
        return _trim(np.transpose(A, [*range(n, A.ndim), *range(n)]))

    @_nargout
    def f_structfun(self, fun, s, *options, nargout=1):
        """``structfun(f, s)``: ``f`` of each field, in a column; with
        ``'UniformOutput', false`` a struct with the same fields."""
        if not isinstance(s, Struct):
            raise MatlabError("structfun: the second input must be a scalar "
                              "struct.")
        out = self.f_cellfun(fun, Cell(list(s.values()), rows=len(s)),
                             *options, nargout=nargout)

        def named(part):
            return Struct(zip(s, part, strict=True)) \
                if isinstance(part, Cell) else part
        return tuple(map(named, out)) if isinstance(out, tuple) else named(out)

    @_nargout
    def f_rat(self, x, tol=None, nargout=1):
        """``[n, d] = rat(x)``: a near fraction, by continued fractions."""
        X = _as2d(np.asarray(x, float))
        cut = float(_scalar_of(tol)) if tol is not None else \
            1e-6 * np.abs(X[np.isfinite(X)]).sum()
        N, D, words = np.zeros(X.shape), np.ones(X.shape), []
        for k in np.ndindex(X.shape):
            v = X[k]
            if not np.isfinite(v):          # 1/0, -1/0 and 0/0
                N[k], D[k] = 0.0 if np.isnan(v) else np.sign(v), 0.0
                words.append("NaN" if np.isnan(v) else "Inf" if v > 0 else "-Inf")
                continue
            whole = int(round_half_away(v))
            (n0, n1), (d0, d1) = (1.0, whole), (0.0, 1.0)
            text, frac, depth = f"{whole}", v - whole, 0
            while abs(v - n1 / d1) > cut and frac:
                flip = 1 / frac
                step = int(round_half_away(flip))
                frac = flip - step
                n0, n1 = n1, n1 * step + n0
                d0, d1 = d1, d1 * step + d0
                text += f" + 1/({step}"
                depth += 1
            N[k], D[k] = n1 * np.sign(d1), abs(d1)
            words.append(text + ")" * depth)
        if nargout >= 2:
            return _out(N), _out(D)
        if len(words) == 1:
            return words[0]
        words = np.array(words, dtype=object).reshape(X.shape).ravel("F")
        wide = max(map(len, words), default=0)
        return CharMatrix([w.ljust(wide) for w in words])

    def f_interpft(self, x, n):
        from scipy.signal import resample
        A = _matrix(x)
        return _out(resample(A, _int(n, "N"), axis=_axis_of(x, None)))

    def f_makima(self, x, y, xq):
        return self.f_interp1(x, y, xq, "makima")

    def f_nanmean(self, x, *dim):
        return self.f_mean(x, *dim, "omitnan")

    def f_nansum(self, x, *dim):
        return self.f_sum(x, *dim, "omitnan")

    def f_nanmax(self, x):
        return self.f_max(x)

    def f_nanmin(self, x):
        return self.f_min(x)

    def f_nanstd(self, x, w=0, *dim):
        return self.f_std(x, w, *dim, "omitnan")

    @_nargout
    def f_histcounts2(self, x, y, *args, nargout=1):
        """``[N, xe, ye] = histcounts2(x, y, nbins)``, or with the edges."""
        x, y = _flat(x).real, _flat(y).real
        if len(args) >= 2 and not isinstance(args[0], str) \
                and _numel(args[0]) > 1:
            xe, ye = _flat(args[0]).real, _flat(args[1]).real
        else:
            bins = [None, None] if not args or isinstance(args[0], str) \
                else list(np.broadcast_to(_flat(args[0]).real, (2,)))
            xe, ye = (_flat(self.f_histcounts(
                v, *([] if n is None else [int(n)]), nargout=2)[1]).real
                for v, n in zip((x, y), bins, strict=True))
        N = np.histogram2d(x, y, [xe, ye])[0]
        out = (_out(N), _out(xe.reshape(1, -1)), _out(ye.reshape(1, -1)))
        return out[0] if nargout <= 1 else out[:nargout]

    def f_cputime(self):
        import time
        return time.process_time()

    def f_etime(self, t2, t1):
        """``etime(clock, t0)``: the later time comes first."""
        from datetime import datetime
        a, b = (_flat(t).real for t in (t2, t1))
        if a.size != 6 or b.size != 6:
            raise MatlabError("Input arguments must be date vectors of six "
                              "elements.")
        days = (datetime(*(int(k) for k in a[:5]))
                - datetime(*(int(k) for k in b[:5])))
        return float(days.total_seconds() + a[5] - b[5])

    # ── sparse test matrices ────────────────────────────────────

    def f_numgrid(self, region, n):
        """``numgrid('S', n)``: the numbers of a region's inner points."""
        n = _int(n, "N")
        x = np.ones((n, 1)) * np.linspace(-1, 1, n)
        y = -x.T
        kind = str(region).upper()
        if kind == "S":
            G = (x > -1) & (x < 1) & (y > -1) & (y < 1)
        elif kind == "L":
            G = (x > -1) & (x < 1) & (y > -1) & (y < 1) & (
                (x > 0) | (y > 0))
        elif kind == "D":
            G = x ** 2 + y ** 2 < 1
        elif kind == "A":
            G = (x ** 2 + y ** 2 < 1) & (x ** 2 + y ** 2 > 1 / 3)
        elif kind == "C":
            G = (x > -1) & (x < 1) & (y > -1) & (y < 1) & (
                (x + 1) ** 2 + (y + 1) ** 2 > 1)
        else:
            raise MatlabError(f"numgrid: Evans has the regions S, L, D, A "
                              f"and C, not '{region}'.")
        flat = G.reshape(-1, order="F")
        out = np.zeros(flat.size)
        out[flat] = np.arange(1.0, flat.sum() + 1)
        return _normalise(out.reshape(n, n, order="F"))

    def f_delsq(self, G):
        """The five-point Laplacian on the region ``numgrid`` numbered."""
        import scipy.sparse as sp

        from .lib_sparse import Sparse
        G = np.asarray(G, float).astype(int)
        flat = G.reshape(-1, order="F")
        p = np.flatnonzero(flat)
        n = p.size
        A = sp.lil_matrix((n, n))
        A.setdiag(4.0)
        for k in (-1, G.shape[0], 1, -G.shape[0]):
            other = flat[p + k]
            hit = other > 0
            A[flat[p[hit]] - 1, other[hit] - 1] = -1.0
        return Sparse(A)

    def _ordering(self, A):
        """A permutation that keeps the factors of a sparse matrix thin."""
        import scipy.sparse as sp
        from scipy.sparse.csgraph import reverse_cuthill_mckee
        M = sp.csr_matrix(getattr(A, "m", A))
        if M.shape[0] != M.shape[1]:
            M = (M.T @ M).tocsr()
        return _out((reverse_cuthill_mckee(M, True) + 1.0).reshape(1, -1))

    f_symamd = f_colamd = f_amd = f_symrcm = _ordering


def _float(x, who: str) -> np.ndarray:
    a = np.asarray(x)
    if a.dtype.kind not in "biufc":
        raise MatlabError(f"{who}: the input must be numeric.")
    if a.dtype.kind in "biu":
        a = a.astype(float)
    return a if a.ndim > 2 else _as2d(a)


def _dense(A) -> np.ndarray:
    return _as2d(np.asarray(A.m.toarray() if hasattr(A, "m") else A))


def _column(items) -> np.ndarray:
    a = np.asarray(items)
    return a[0].item() if a.size == 1 else a.reshape(-1, 1)


def _spectrum(fn, x, m=None, n=None):
    A = _float(x, "fft2")
    size = None if m is None else (_int(m, "M"),
                                   _int(m if n is None else n, "N"))
    out = fn(A, s=size, axes=(0, 1))
    return _out(_real_when_symmetric(out)) if fn is np.fft.ifft2 \
        else _normalise(out)


def _real_when_symmetric(z: np.ndarray) -> np.ndarray:
    """An inverse transform whose imaginary part is only round-off."""
    size = np.abs(z).max(initial=0.0)
    return z.real if np.abs(z.imag).max(initial=0.0) <= 1e-13 * size else z


def _pages(X) -> np.ndarray:
    a = _whole(X)
    return a if a.ndim == 2 else np.moveaxis(a, (0, 1), (-2, -1))


def _whole(X) -> np.ndarray:
    """At least 2-D, with the pages of a larger array kept."""
    a = np.asarray(X)
    return a if a.ndim > 2 else _as2d(a)


def _trim(a: np.ndarray):
    """Without trailing dimensions of 1, as MATLAB keeps arrays."""
    while a.ndim > 2 and a.shape[-1] == 1:
        a = a[..., 0]
    return _out(a)


def _from_pages(a: np.ndarray):
    return _out(a if a.ndim == 2 else np.moveaxis(a, (-2, -1), (0, 1)))


def _page_op(X, op):
    word = str(op).lower()
    if word == "none":
        return X
    a = np.swapaxes(_whole(X), 0, 1)
    return _out(np.conj(a) if word == "ctranspose" else a)


def _tail(word) -> str:
    low = str(word).lower()
    if low not in ("lower", "upper"):
        raise MatlabError("The tail must be 'lower' or 'upper'.")
    return low


def _keep_nan(fn):
    """``movmax`` and ``movmin`` give NaN for a window that has one."""
    return lambda part: math.nan if np.isnan(part).any() else fn(part)


def _metric(name) -> str:
    known = {"euclidean": "euclidean", "squaredeuclidean": "sqeuclidean",
             "cityblock": "cityblock", "chebychev": "chebyshev",
             "cosine": "cosine", "correlation": "correlation",
             "hamming": "hamming", "minkowski": "minkowski"}
    word = str(name).lower()
    if word not in known:
        raise MatlabError(f"Unrecognized distance '{name}'.")
    return known[word]


class Interpolant:
    """``F = griddedInterpolant(...)``: call it with the query points."""

    _ml_function = True
    _ml_nargout = False

    def __init__(self, kind, value, method, outside) -> None:
        self.ml_class = kind
        self.value = value
        self.Method, self.ExtrapolationMethod = method, outside
        self.__name__ = kind

    def __call__(self, *q, **_):
        return self.value(*q)

    def __repr__(self) -> str:
        return (f"  {self.ml_class} with properties:\n\n"
                f"                 Method: '{self.Method}'\n"
                f"    ExtrapolationMethod: '{self.ExtrapolationMethod}'")


# ── distributions ───────────────────────────────────────────────
#
# MATLAB's name → SciPy's distribution, its default parameters and how the
# parameters map to SciPy's.

_DISTRIBUTIONS = {
    "exp": ("expon", (1.0,), lambda mu: {"scale": mu}),
    "unif": ("uniform", (0.0, 1.0), lambda a, b: {"loc": a, "scale": b - a}),
    "bino": ("binom", None, lambda n, p: {"n": n, "p": p}),
    "poiss": ("poisson", None, lambda lam: {"mu": lam}),
    "geo": ("geom", None, lambda p: {"p": p, "loc": -1}),
    "t": ("t", None, lambda v: {"df": v}),
    "chi2": ("chi2", None, lambda v: {"df": v}),
    "f": ("f", None, lambda a, b: {"dfn": a, "dfd": b}),
    "gam": ("gamma", (None, 1.0), lambda a, b: {"a": a, "scale": b}),
    "beta": ("beta", None, lambda a, b: {"a": a, "b": b}),
    "logn": ("lognorm", (0.0, 1.0),
             lambda m, s: {"s": s, "scale": np.exp(m)}),
    "wbl": ("weibull_min", (1.0, 1.0), lambda a, b: {"c": b, "scale": a}),
    "rayl": ("rayleigh", (1.0,), lambda b: {"scale": b}),
    "norm": ("norm", (0.0, 1.0), lambda m, s: {"loc": m, "scale": s}),
    "unid": ("randint", None, lambda n: {"low": 1, "high": n + 1}),
}


def _parameters(name: str, given: list):
    defaults, make = _DISTRIBUTIONS[name][1:]
    count = make.__code__.co_argcount
    if defaults is not None:
        given = given + [d for d in defaults[len(given):]]
    if len(given) != count or any(g is None for g in given):
        if len(given) > count:
            raise too_many_inputs()
        raise MatlabError("Not enough input arguments.", "MATLAB:minrhs")
    return [np.asarray(g, float) for g in given], make


def _evaluator(name: str, which: str):
    def f(self, x, *params):
        from scipy import stats
        upper = False
        if which == "cdf" and params and isinstance(params[-1], str):
            upper = _tail(params[-1]) == "upper"
            params = params[:-1]
        dist = getattr(stats, _DISTRIBUTIONS[name][0])
        if len(params) > _DISTRIBUTIONS[name][2].__code__.co_argcount:
            raise too_many_inputs()
        values, make = _parameters(name, list(params))
        method = {"cdf": dist.sf if upper else dist.cdf, "inv": dist.ppf,
                  "pdf": getattr(dist, "pmf", None) or getattr(
                      dist, "pdf", None)}[which]

        def at(x, *p):
            out = method(x, **make(*p))
            if which == "inv" and name in ("bino", "poiss", "geo"):
                out = np.where(x == 0, 0.0, out)
            return out
        return self._elementwise(at, x, *values)
    f.__name__ = f"f_{name}{which}"
    return f


def _sampler(name: str):
    def f(self, *args):
        from scipy import stats
        count = _DISTRIBUTIONS[name][2].__code__.co_argcount
        values, make = _parameters(name, list(args[:count]))
        shape = _size(args[count:]) if len(args) > count else \
            np.broadcast_shapes(*(v.shape for v in values))
        for v in values:
            if v.size != 1 and v.shape != tuple(shape):
                raise MatlabError("Size information is inconsistent.")
        dist = getattr(stats, _DISTRIBUTIONS[name][0])
        out = dist.rvs(**make(*values), size=shape or None)
        return _out(np.asarray(out, float))
    f.__name__ = f"f_{name}rnd"
    return f


def add_distributions(library: type) -> None:
    """Give ``library`` the ``…pdf``, ``…cdf``, ``…inv`` and ``…rnd`` of each
    distribution it does not have yet."""
    for name in _DISTRIBUTIONS:
        for which in ("pdf", "cdf", "inv"):
            if not hasattr(library, f"f_{name}{which}"):
                setattr(MathLibrary, f"f_{name}{which}",
                        _evaluator(name, which))
        if not hasattr(library, f"f_{name}rnd"):
            setattr(MathLibrary, f"f_{name}rnd", _sampler(name))
