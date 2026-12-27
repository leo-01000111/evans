"""
Arrays with more than two dimensions, a page at a time
======================================================
Many library functions work down the columns of a matrix, or along ``dim``.
On an N-D array each of its pages is such a matrix. :func:`paged` wraps a
function that knows matrices only: without it the pages were read side by
side, as one wide matrix, and the answer came back in that shape.
"""

from __future__ import annotations

import functools
import inspect

import numpy as np

#: name -> (position of the data, position of ``dim`` or None). A function
#: that also takes a word where ``dim`` may stand is fine: only a number counts.
PAGED: dict[str, tuple[int, int | None]] = {
    "mode": (0, 1), "var": (0, 2), "nanstd": (0, 2),
    "iqr": (0, 1), "skewness": (0, 2), "kurtosis": (0, 2), "mad": (0, 2),
    "prctile": (0, 2), "quantile": (0, 2), "geomean": (0, 1), "harmmean": (0, 1),
    "peak2peak": (0, 1), "rssq": (0, 1), "zscore": (0, 2), "normalize": (0, 1),
    "movmean": (0, 2), "movsum": (0, 2), "movmedian": (0, 2), "movmax": (0, 2),
    "movmin": (0, 2), "movstd": (0, 2), "movvar": (0, 2), "movprod": (0, 2),
    "smoothdata": (0, 1), "fillmissing": (0, 2), "isoutlier": (0, None),
    "detrend": (0, None), "filter": (2, 4), "medfilt1": (0, None),
    "unwrap": (0, 2), "hilbert": (0, None), "dct": (0, None), "idct": (0, None),
    "fft": (0, 2), "ifft": (0, 2), "histc": (0, 2),
    "downsample": (0, None), "upsample": (0, None),
}

#: Functions of a matrix that have no meaning for more dimensions.
FLAT_ONLY = ("cov", "corrcoef", "triu", "tril", "kron")


def _trapezoid(args) -> tuple[int, int | None]:
    """``trapz(Y)``, ``trapz(Y, dim)``, ``trapz(X, Y)``, ``trapz(X, Y, dim)``."""
    if len(args) == 1 or len(args) == 2 and np.size(args[1]) == 1:
        return 0, 1
    return 1, 2


def _matrix(x) -> np.ndarray:
    a = np.asarray(x)
    return a.reshape(1, -1) if a.ndim < 2 else a


def argument_count(method):
    """A check that a call has as many arguments as ``method`` takes: a
    wrapper hides the count from the caller, who words that error."""
    slots = [p for p in inspect.signature(method).parameters.values()
             if p.name not in ("self", "nargout")]
    least = sum(p.default is p.empty and p.kind is not p.VAR_POSITIONAL for p in slots)
    most = 99 if any(p.kind is p.VAR_POSITIONAL for p in slots) else len(slots)

    def check(args):
        from .matlab_runtime import MatlabError, too_many_inputs
        if len(args) > most:
            raise too_many_inputs()
        if len(args) < least:
            raise MatlabError("Not enough input arguments.", "MATLAB:minrhs")
    return check


def paged(name: str, method, where):
    """``method`` (a library function) for data of any number of dimensions."""
    counted = argument_count(method)

    @functools.wraps(method)
    def run(self, *args, **kwargs):
        counted(args)
        if not any(isinstance(a, np.ndarray) and a.ndim > 2 for a in args):
            return method(self, *args, **kwargs)
        from .matlab_runtime import MatlabError, _nd, _normalise
        if where is None:
            raise MatlabError(f"{name}: the input must be a matrix, not an array "
                              f"with more dimensions.")
        at, dim_at = where(args) if callable(where) else where
        x = args[at] if at < len(args) else None
        if not (isinstance(x, np.ndarray) and x.ndim > 2):
            return method(self, *args, **kwargs)
        dim = args[dim_at] if dim_at is not None and dim_at < len(args) else None
        given = isinstance(dim, (int, float, np.number)) and not isinstance(dim, bool)
        if any(isinstance(a, str) and a.lower() == "all" for a in args) \
                or dim is not None and not given and not isinstance(dim, str) \
                and np.size(dim):
            return method(self, *args, **kwargs)     # one answer for all of x
        if not x.size:
            return method(self, *args, **kwargs)
        args = list(args)
        axis = int(dim) - 1 if given and dim >= 1 and dim == int(dim) else None
        if axis is None and x.shape[:2] == (1, 1):
            axis = next((k for k, n in enumerate(x.shape) if n > 1), 0)
        turned = axis is not None and axis >= 2
        if turned:                      # along a page's depth: stand it upright
            x = np.moveaxis(x.reshape(x.shape + (1,) * (axis + 1 - x.ndim)), axis, 0)
            if given:
                args[dim_at] = 1
        pages = x.reshape(x.shape[:2] + (-1,), order="F")
        done = []
        for k in range(pages.shape[2]):
            args[at] = _normalise(pages[:, :, k])
            if turned and pages.shape[1] == 1:
                args[at] = pages[:, :, k]
            done.append(method(self, *args, **kwargs))

        def joined(parts):
            parts = [_matrix(p) for p in parts]
            out = np.stack(parts, axis=2).reshape(
                parts[0].shape + x.shape[2:], order="F")
            if turned:
                out = np.moveaxis(out, 0, axis)
            return _nd(out)

        if done and isinstance(done[0], tuple):
            return tuple(joined(parts) for parts in zip(*done, strict=True))
        return joined(done)
    return run


def install(library) -> None:
    """Wrap the functions of ``library`` listed here."""
    table = dict(PAGED, trapz=_trapezoid, cumtrapz=_trapezoid,
                 **dict.fromkeys(FLAT_ONLY))
    for name, where in table.items():
        setattr(library, f"f_{name}",
                paged(name, getattr(library, f"f_{name}"), where))
