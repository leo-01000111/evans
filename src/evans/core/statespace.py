"""
State-space models: construction, conversion, canonical forms, modes.
=====================================================================
The entry point to the modern-control half. Everything here works on
:class:`control.StateSpace`; :mod:`evans.core.structural` adds the
structural questions (controllability, observability) and
:mod:`evans.core.statefbk` the design ones.

Modal decomposition
-------------------
The useful thing a state-space model offers over a transfer function is that
it shows *why* a response looks the way it does. Diagonalising ``A`` splits the
free response into independent modes ``e^{λᵢt}``, and the residues say how
strongly each one is excited by the input and seen at the output — which is
exactly the information a pole/zero plot hides when a mode nearly cancels.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import control as ctl
import numpy as np

from ..numerics import own_units, to_ss
from .tf_utils import PoleInfo, pole_info, ss_to_tf, strip_origin


class StateSpaceError(ValueError):
    """The state-space model is malformed or cannot be converted."""


# ──────────────────────────────────────────────────────────────
#  Construction and conversion
# ──────────────────────────────────────────────────────────────

def state_space(A, B, C, D=None) -> ctl.StateSpace:
    """Build a :class:`control.StateSpace`, checking the shapes agree."""
    for name, matrix in zip("ABCD", (A, B, C, D), strict=True):
        if matrix is not None and np.iscomplexobj(matrix) \
                and np.any(np.imag(matrix)):
            raise StateSpaceError(
                f"{name} is complex, and Evans models are real.")
    A, B, C, D = (M if M is None or not np.iscomplexobj(M) else np.real(M)
                  for M in (A, B, C, D))
    A = np.atleast_2d(np.asarray(A, dtype=float))
    if A.shape[0] != A.shape[1]:
        raise StateSpaceError(
            f"A must be square; got {A.shape[0]}×{A.shape[1]}")
    n = A.shape[0]

    B = np.atleast_2d(np.asarray(B, dtype=float))
    if B.shape[0] != n:
        B = B.T if B.T.shape[0] == n else B
    if B.shape[0] != n:
        raise StateSpaceError(
            f"B must have {n} rows to match A; got {B.shape[0]}")

    C = np.atleast_2d(np.asarray(C, dtype=float))
    if C.shape[1] != n:
        C = C.T if C.T.shape[1] == n else C
    if C.shape[1] != n:
        raise StateSpaceError(
            f"C must have {n} columns to match A; got {C.shape[1]}")

    if D is None:
        D = np.zeros((C.shape[0], B.shape[1]))
    D = np.atleast_2d(np.asarray(D, dtype=float)).reshape(
        C.shape[0], B.shape[1])
    return ctl.ss(A, B, C, D)


def from_tf(tf: ctl.TransferFunction) -> ctl.StateSpace:
    """Transfer function → state space, in controllable canonical form."""
    return to_ss(tf)


def to_tf(sys: ctl.StateSpace) -> ctl.TransferFunction:
    """State space → transfer function."""
    return ss_to_tf(sys)


def similarity_transform(sys: ctl.StateSpace, T: np.ndarray) -> ctl.StateSpace:
    """
    Change of state coordinates ``z = T⁻¹x``.

    The transfer function is invariant under this — which is the point: the
    same system has infinitely many state-space realisations, and choosing a
    good one is what the canonical forms below are for.
    """
    T = np.atleast_2d(np.asarray(T, dtype=float))
    if T.shape[0] != T.shape[1] or T.shape[0] != sys.nstates:
        raise StateSpaceError(
            f"T must be {sys.nstates}×{sys.nstates}; got {T.shape}")
    # The rows are in the units of the old states: judge them at one size.
    row = np.linalg.norm(T, axis=1)
    row = np.where(row > 0, row, 1.0)
    if np.linalg.matrix_rank(T / row[:, None]) < len(T):
        raise StateSpaceError(
            "T is singular, so it is not a change of coordinates")
    Ti = np.linalg.inv(T / row[:, None]) / row
    return ctl.ss(Ti @ sys.A @ T, Ti @ sys.B, sys.C @ T, sys.D, sys.dt)


def controllable_form(sys: ctl.StateSpace) -> ctl.StateSpace:
    """Controllable (companion) canonical form."""
    return _canonical(sys, "reachable")


def observable_form(sys: ctl.StateSpace) -> ctl.StateSpace:
    """Observable canonical form."""
    return _canonical(sys, "observable")


def modal_form(sys: ctl.StateSpace) -> ctl.StateSpace:
    """
    Modal form: ``A`` block-diagonal, one block per mode.

    Real eigenvalues give 1×1 blocks and complex pairs give 2×2 blocks
    ``[[σ, ω], [−ω, σ]]``, so the states *are* the modes and the coupling
    between them is visible as exactly zero.

    Built from an eigendecomposition rather than ``control.canonical_form``,
    which routes the modal case through slycot's ``mb03rd`` and is therefore
    unavailable without a Fortran toolchain.
    """
    A = np.atleast_2d(np.asarray(sys.A, dtype=float))
    if A.size == 0:
        return sys

    eigenvalues, vectors = np.linalg.eig(A)
    columns: list[np.ndarray] = []
    used = np.zeros(len(eigenvalues), dtype=bool)

    for i, lam in enumerate(eigenvalues):
        if used[i]:
            continue
        if abs(lam.imag) <= 1e-12 * abs(lam):
            used[i] = True
            columns.append(np.real(vectors[:, i]))
            continue
        # A conjugate pair contributes the real and imaginary parts of one
        # eigenvector; together they span the same real 2-D invariant
        # subspace, and in that basis the block is a scaled rotation.
        partner = next(
            (j for j in range(i + 1, len(eigenvalues))
             if not used[j] and abs(eigenvalues[j] - np.conj(lam))
             <= 1e-9 * abs(lam)),
            None)
        if partner is None:
            raise StateSpaceError(
                f"eigenvalue {lam} has no conjugate partner, which cannot "
                f"happen for a real A — the matrix may be badly conditioned")
        used[i] = used[partner] = True
        columns.append(np.real(vectors[:, i]))
        columns.append(np.imag(vectors[:, i]))

    T = np.column_stack(columns)
    # Judged with the states of about one size: in companion form at 1e4 rad/s
    # the rows of T span twelve decades. A repeated pole that lacks an
    # eigenvector comes out as nearly parallel ones: a double pole gives a
    # condition number near 1e8. Distinct poles of a model sampled fast come
    # close to that too: they pass when the answer keeps the response.
    judged = vectors / own_units(sys)[3][:, None]
    try:
        out = similarity_transform(sys, T)
        usable = (np.linalg.cond(judged / np.linalg.norm(judged, axis=0)) <= 1e6
                  or (_distinct(eigenvalues, 1.0 if sys.isdtime(strict=True) else 0.0)
                      and _same_response(sys, out)))
    except (np.linalg.LinAlgError, StateSpaceError):
        usable = False
    if not usable:
        raise StateSpaceError(
            "A is defective or very close to it (it has no usable eigenvector "
            "basis), so it cannot be put in modal form. A repeated eigenvalue with too few "
            "eigenvectors needs a Jordan form, which is not numerically "
            "computable."
        )
    return out


def _distinct(poles, origin: float) -> bool:
    """Whether every two poles are apart, next to their distance from where a
    slow one lies (0, or 1 for a discrete model)."""
    size = np.abs(poles - origin)
    apart = np.abs(poles[:, None] - poles)
    np.fill_diagonal(apart, np.inf)
    return bool((apart > 1e-3 * np.maximum(size[:, None], size)).all())


def _same_response(one: ctl.StateSpace, other: ctl.StateSpace) -> bool:
    """Whether two models answer alike to six digits, at rest and at the
    speed of each pole."""
    discrete = ctl.isdtime(one, strict=True)
    poles = np.linalg.eigvals(one.A).astype(complex)
    if discrete:
        poles = np.log(np.where(np.abs(poles) > 1e-9, poles, 1e-9))
    size = np.abs(poles)
    points = 1j * np.concatenate([size / 10, size, size * 3])
    if discrete:
        points = np.exp(np.minimum(np.abs(points), np.pi) * 1j)
    eye = np.eye(len(one.A))
    with np.errstate(all="ignore"):
        a, b = (np.array([M.C @ np.linalg.solve(s * eye - M.A, M.B) for s in points])
                for M in (one, other))
    return bool(np.abs(a - b).max() <= 1e-6 * np.abs(a).max())


def _canonical(sys: ctl.StateSpace, form: str) -> ctl.StateSpace:
    """
    Worked out in units of the model's own speed, output and input: the
    transformation holds powers of ``A``, which overflow the digits of a
    model that lives at 1e-7 or 1e7 rad/s.
    """
    n = sys.nstates
    own, pace, gain, _ = own_units(sys)
    try:
        result = ctl.canonical_form(ctl.ss(own.A, own.B, own.C, own.D), form)
    except Exception as exc:
        raise StateSpaceError(
            f"could not compute the {form} form: {exc}. "
            f"A non-minimal or defective realisation often cannot be put in "
            f"canonical form; try minimal() first."
        ) from exc
    small = result[0] if isinstance(result, tuple) else result
    if n == 0:
        return small
    # Back again, with the ones beside the diagonal kept ones.
    d = pace ** np.arange(n)
    A = pace * small.A * (d / d[:, None] if form == "reachable"
                          else d[:, None] / d)
    if form == "reachable":
        B, C = small.B / d[:, None], small.C * d * gain * pace
    else:
        B, C = small.B * d[:, None] * gain * pace, small.C / d
    return ctl.ss(A, B, C, sys.D, sys.dt)


#: MATLAB's default for ``minreal``.
SQRT_EPS = float(np.sqrt(np.finfo(float).eps))


def minimal(sys: ctl.StateSpace, tol: float = SQRT_EPS) -> ctl.StateSpace:
    """
    Smallest realisation with the same transfer function.

    Removes states that are uncontrollable or unobservable — the modes a
    transfer function cannot see. Comparing ``sys.nstates`` before and after
    is the quickest test of whether a realisation is minimal.

    Implemented here rather than via ``control.minreal``, which needs slycot
    (``tb01pd``) and therefore a Fortran toolchain. The states are scaled
    first, then the staircase algorithm keeps the controllable part and, on
    the dual model, the observable part. It works by orthogonal steps from
    ``B``, one power of ``A`` at a time, with a rank test on each block: the
    controllability matrix ``[B AB A²B …]`` spans many decades as soon as the
    poles do, and its small singular values are not uncontrollable states.

    A block counts as zero below ``tol`` times the norm of the scaled ``A``.
    Whatever is removed, the frequency response is compared before and after;
    if it moved, a smaller tolerance is tried, down to round-off, and failing
    that the model comes back as it was.
    """
    A = np.atleast_2d(np.asarray(sys.A, dtype=float))
    if A.size == 0:
        return sys
    own, pace, gain, _ = own_units(sys)
    A, B, C = _scaled_states(*(np.asarray(M) for M in (own.A, own.B, own.C)))
    D = np.asarray(own.D)
    omega = _probe_frequencies(A, bool(sys.dt))
    before = _response(A, B, C, D, omega)

    # Sampled fast, A is nearly the identity and the link between two states
    # looks like nothing next to it: what counts is how A differs from it.
    centre = np.trace(A) / len(A) if sys.dt else 0.0
    A0 = A - centre * np.eye(len(A))
    level = float(tol)
    while level >= 1e-15:
        small = _keep_controllable(A0, B, C, level)
        # Observability of (A, C) is controllability of (Aᵀ, Cᵀ), so the
        # same routine does both.
        At, Ct, Bt = _keep_controllable(small[0].T, small[2].T, small[1].T,
                                        level)
        small = At.T + centre * np.eye(len(At)), Bt.T, Ct.T
        if len(small[0]) == len(A):
            return sys
        after = _response(*small, D, omega)
        size = np.linalg.norm(before, axis=(1, 2))
        moved = np.linalg.norm(after - before, axis=(1, 2))
        # Each pair of input and output on its own too: a small one must not
        # disappear beside a large one.
        entry, gone = np.abs(before), np.abs(after - before)
        peak = np.max(entry, axis=0, initial=0.0)
        whole = np.max(size, initial=0.0)
        # What is asked for with a larger tolerance may move that much.
        share = max(1e-6, 10 * tol)
        if np.all(moved <= share * size + 1e-12 * whole) and np.all(
                gone <= 10 * share * entry + share * peak + 1e-13 * whole):
            A, B, C = small
            return ctl.ss(A * pace, B * pace, C * gain, D * gain, sys.dt)
        level /= 10
    return sys


def _scaled_states(A, B, C):
    """
    The model with each state in units that make its row of ``[A B]`` and its
    column of ``[A; C]`` alike, by powers of two (so without rounding).

    ``B`` and ``C`` are brought to the size of ``A`` for the comparison only.
    """
    size = np.linalg.norm(A) or 1.0
    b = B * size / (np.linalg.norm(B) or 1.0)
    c = C * size / (np.linalg.norm(C) or 1.0)
    d = np.ones(len(A))
    off = np.abs(A - np.diag(np.diag(A)))
    for _ in range(100):
        changed = False
        for i in range(len(A)):
            row = (off[i] @ (d / d[i])) + np.abs(b[i]).sum() / d[i]
            col = (off[:, i] @ (d[i] / d)) + np.abs(c[:, i]).sum() * d[i]
            if not (row and col):
                continue
            step = 2.0 ** round(0.5 * np.log2(row / col))
            if step != 1.0:
                d[i] *= step
                changed = True
        if not changed:
            break
    return A / d[:, None] * d, B / d[:, None], C * d


def _probe_frequencies(A, discrete: bool) -> np.ndarray:
    """Points ``s`` (or ``z``) spread over the frequencies of the modes."""
    poles = np.linalg.eigvals(A)
    if discrete:
        away = np.abs(poles - 1)
        low = min(np.min(away[away > 1e-12], initial=1.0), 1.0) / 10
        points = np.exp(1j * np.append(np.geomspace(low, 3.0, 40), np.pi))
    else:
        size = np.abs(poles)
        size = size[size > 1e-12 * np.max(size, initial=0.0)]
        low, high = (size.min(), size.max()) if size.size else (1.0, 1.0)
        points = 1j * np.geomspace(low / 10, high * 10, 60)
    # Off any pole that sits on the axis.
    return np.array([p for p in points
                     if np.min(np.abs(poles - p)) > 1e-6 * abs(p)])


def _response(A, B, C, D, points) -> np.ndarray:
    eye = np.eye(len(A))
    return np.array([C @ np.linalg.solve(p * eye - A, B) + D if len(A) else D
                     for p in points], dtype=complex)


def _keep_controllable(A, B, C, tol: float):
    """
    The controllable part of a realisation, by the staircase algorithm.

    Each pass rotates what the last block reaches in one more step of ``A``
    to the front of the remaining states, until it reaches nothing new.
    """
    n = len(A)
    size = np.linalg.norm(A, 2) if n else 0.0
    Q = np.eye(n)
    F = Q.T @ A @ Q
    block = B
    limit = tol * (np.linalg.norm(B, 2) if B.size else 0.0)
    kept = 0
    while kept < n:
        U, s, _ = np.linalg.svd(block)
        rank = int(np.sum(s > limit))
        if rank == 0:
            break
        Q[:, kept:] = Q[:, kept:] @ U
        F = Q.T @ A @ Q
        last, kept = kept, kept + rank
        block = F[kept:, last:kept]
        limit = tol * size
    if kept == n:
        return A, B, C
    T = Q[:, :kept]
    return T.T @ A @ T, T.T @ B, C @ T


# ──────────────────────────────────────────────────────────────
#  Pole-zero cancellation
# ──────────────────────────────────────────────────────────────

def cancel_common(tf: ctl.TransferFunction,
                  tol: float | None = None) -> ctl.TransferFunction:
    """
    ``tf`` without the pole-zero pairs that coincide, its denominator monic.

    A pair goes when the two are within ``tol`` of each other relative to
    their size (MATLAB's default, ``sqrt(eps)``). Without a ``tol`` it must
    also be out of reach of the response: two roots 1e-8 apart are no pair
    when the stability boundary is 1e-8 away as well, which happens near
    ``z = 1`` at a fast sample rate.
    """
    num = np.trim_zeros(np.asarray(tf.num[0][0], dtype=float), "f")
    den = np.trim_zeros(np.asarray(tf.den[0][0], dtype=float), "f")
    if not num.size:
        return ctl.tf([0.0], [1.0], tf.dt)
    gain = num[0] / den[0]
    zeros, poles = _exact_roots(num), _exact_roots(den)
    near = SQRT_EPS if tol is None else float(tol)

    pairs = sorted(
        ((abs(z - p), i, j) for i, z in enumerate(zeros)
         for j, p in enumerate(poles)
         if abs(z - p) <= near * max(abs(z), abs(p))
         and (tol is not None or _harmless(z, p, bool(tf.dt)))),
        key=lambda pair: pair[0])
    gone_z: set[int] = set()
    gone_p: set[int] = set()
    for _, i, j in pairs:
        if i in gone_z or j in gone_p:
            continue
        # A complex pair goes as a whole, or the model would not be real.
        mates = [(i, j)]
        if zeros[i].imag and poles[j].imag:
            mates.append((_conjugate(zeros, i, gone_z),
                          _conjugate(poles, j, gone_p)))
        elif zeros[i].imag or poles[j].imag:
            continue
        if any(a is None or b is None for a, b in mates):
            continue
        gone_z.update(a for a, _ in mates)
        gone_p.update(b for _, b in mates)
    if not gone_z:
        return ctl.tf(num / den[0], den / den[0], tf.dt)
    rest_z = [z for i, z in enumerate(zeros) if i not in gone_z]
    rest_p = [p for j, p in enumerate(poles) if j not in gone_p]
    return ctl.tf(gain * np.real(np.atleast_1d(np.poly(rest_z))),
                  np.real(np.atleast_1d(np.poly(rest_p))), tf.dt)


def _harmless(z: complex, p: complex, discrete: bool) -> bool:
    """Whether ``(s − z)/(s − p)`` is 1 all along the stability boundary."""
    gap = abs(z - p)
    margin = abs(abs(p) - 1) if discrete else abs(p.real)
    return gap <= 1e-4 * margin or gap <= 1e-12 * abs(p)


def _conjugate(roots, i: int, gone: set[int]) -> int | None:
    want = np.conj(roots[i])
    return min((k for k in range(len(roots)) if k != i and k not in gone
                and roots[k].imag * want.imag > 0
                and abs(roots[k] - want) <= 1e-8 * abs(want)),
               key=lambda k: abs(roots[k] - want), default=None)


def _exact_roots(p: np.ndarray) -> np.ndarray:
    """
    The roots of ``p``, a repeated one as itself.

    The root finder scatters an m-fold root by about ``eps**(1/m)``, 1e-5 for
    a triple one, though the mean of the group stays exact. Groups are
    replaced by their mean at the widest spacing for which the product still
    gives ``p`` back to round-off: then both are the same polynomial.
    """
    p = strip_origin(p)
    at_origin = len(p) - len(np.trim_zeros(p, "b"))
    p = p[:len(p) - at_origin] / p[0]
    roots = np.roots(p).astype(complex)
    for radius in (0.1, 0.03, 0.01, 3e-3, 1e-3, 1e-4, 1e-5, 1e-6, 1e-7):
        grouped = _grouped(roots, radius)
        if grouped is None:
            continue
        slack = np.real(np.poly(-np.abs(grouped)))
        if np.all(np.abs(np.real(np.poly(grouped)) - p) <= 1e-13 * slack):
            roots = grouped
            break
    return np.concatenate([roots, np.zeros(at_origin, dtype=complex)])


def _grouped(roots: np.ndarray, radius: float) -> np.ndarray | None:
    """Every group of roots within ``radius`` of a neighbour (relative) at
    its mean; None when there is no group."""
    label = np.arange(len(roots))
    for i in range(len(roots)):
        for j in range(i):
            if abs(roots[i] - roots[j]) <= radius * max(abs(roots[i]),
                                                        abs(roots[j])):
                label[label == label[i]] = label[j]
    if len(set(label)) == len(roots):
        return None
    out = roots.copy()
    for k in set(label):
        mean = roots[label == k].mean()
        if abs(mean.imag) <= 1e-12 * abs(mean):
            mean = mean.real
        out[label == k] = mean
    return out


# ──────────────────────────────────────────────────────────────
#  Zeros
# ──────────────────────────────────────────────────────────────

def zeros_of(sys) -> np.ndarray:
    """
    The zeros of a model; for state space the invariant zeros, where the
    system matrix ``[A − sI, B; C, D]`` loses rank.

    ``control.zeros`` finds them as a generalised eigenvalue problem, which
    needs as many inputs as outputs, and can turn a zero at infinity into a
    finite one at 1e15.
    """
    if isinstance(sys, ctl.StateSpace):
        return _invariant_zeros(sys)
    return np.atleast_1d(ctl.zeros(sys))


def _invariant_zeros(sys: ctl.StateSpace) -> np.ndarray:
    """
    The reduction of Emami-Naeini and Van Dooren (Automatica 18, 1982): cut
    the model down, by orthogonal steps, to one with the same zeros and an
    invertible ``D``, whose zeros are the eigenvalues of ``A − B·D⁻¹·C``.
    """
    A, B, C, D = (np.atleast_2d(np.asarray(M, dtype=float))
                  for M in (sys.A, sys.B, sys.C, sys.D))
    if not A.size:
        return np.zeros(0, dtype=complex)
    A, B, C = _scaled_states(A, B, C)
    # The zeros do not change with the units of the inputs and outputs: give
    # every column of B and every row of C the size of A.
    size = np.linalg.norm(A) or 1.0
    b, c = np.linalg.norm(B, axis=0), np.linalg.norm(C, axis=1)
    b, c = np.where(b, b, size) / size, np.where(c, c, size) / size
    B, C, D = B / b, C / c[:, None], D / b / c[:, None]
    tol = 1e-10 * np.linalg.norm(np.block([[A, B], [C, D]]), 2)
    A, B, C, D = _full_row_rank(A, B, C, D, tol)
    At, Ct, Bt, Dt = _full_row_rank(A.T, C.T, B.T, D.T, tol)
    A, B, C, D = At.T, Bt.T, Ct.T, Dt.T
    if not A.size:
        return np.zeros(0, dtype=complex)
    if D.size:
        A = A - B @ np.linalg.solve(D, C)
    return np.linalg.eigvals(A).astype(complex)


def _full_row_rank(A, B, C, D, tol: float):
    """A model with the same zeros whose ``D`` has full row rank."""
    while len(A) and len(D):
        U, s, _ = np.linalg.svd(D)
        rank = int(np.sum(s > tol))
        C, D = U.T @ C, U.T @ D
        free, C, D = C[rank:], C[:rank], D[:rank]
        if not len(free):
            break
        # Outputs with no direct term hold the states they see at zero;
        # what drives those states becomes the new output.
        _, s, Vt = np.linalg.svd(free)
        seen = int(np.sum(s > tol))
        if not seen:
            break
        V = np.vstack([Vt[seen:], Vt[:seen]]).T
        left = len(A) - seen
        A, B, C = V.T @ A @ V, V.T @ B, C @ V
        C = np.vstack([C[:, :left], A[left:, :left]])
        D = np.vstack([D, B[left:]])
        A, B = A[:left, :left], B[:left]
    return A, B, C, D


# ──────────────────────────────────────────────────────────────
#  Analysis
# ──────────────────────────────────────────────────────────────

@dataclass
class Mode:
    """One eigenvalue of ``A``, with how it couples to the input and output."""
    eigenvalue:   complex
    eigenvector:  np.ndarray
    info:         PoleInfo
    input_coupling:  float     # |left eigenvector · B|  — excitability
    output_coupling: float     # |C · right eigenvector| — visibility
    residue:      complex      # product of the two: contribution to C(sI−A)⁻¹B
    multiplicity: int = 1
    residue_scale: float = 1.0  # the residue with nothing cancelling in it

    @property
    def visible(self) -> bool:
        """
        Whether this mode appears in the transfer function at all.

        A mode with no input coupling is uncontrollable; with no output
        coupling, unobservable. Either way the transfer function does not show
        it, which is exactly how an unstable mode hides.
        """
        return abs(self.residue) > 1e-9 * self.residue_scale


@dataclass
class StateSpaceInfo:
    """Everything the State Space tab displays."""
    sys:        ctl.StateSpace
    n_states:   int
    n_inputs:   int
    n_outputs:  int
    eigenvalues: np.ndarray
    modes:      list[Mode]
    stable:     bool
    transmission_zeros: np.ndarray
    dc_gain:    float
    is_minimal: bool
    n_minimal:  int
    notes:      list[str] = field(default_factory=list)

    def summary(self) -> str:
        lines = [
            f"{self.n_states} states, {self.n_inputs} input(s), "
            f"{self.n_outputs} output(s)",
            "stable" if self.stable else "UNSTABLE",
            f"minimal: {'yes' if self.is_minimal else f'no — {self.n_minimal} '
                                                      f'states suffice'}",
        ]
        lines.extend(f"⚠ {n}" for n in self.notes)
        return "\n".join(lines)


def analyse(sys: ctl.StateSpace) -> StateSpaceInfo:
    """Eigenvalues, modes, zeros and minimality of a state-space model."""
    A = np.atleast_2d(np.asarray(sys.A, dtype=float))
    B = np.atleast_2d(np.asarray(sys.B, dtype=float))
    C = np.atleast_2d(np.asarray(sys.C, dtype=float))

    eigenvalues, right = np.linalg.eig(A) if A.size else (np.zeros(0),
                                                          np.zeros((0, 0)))
    modes = _modes(A, B, C, eigenvalues, right)

    notes: list[str] = []
    try:
        zeros = zeros_of(sys)
    except Exception as exc:  # noqa: BLE001
        zeros = np.zeros(0, dtype=complex)
        notes.append(f"the zeros could not be computed: {exc}")

    try:
        dc = float(np.atleast_2d(ctl.dcgain(sys))[0, 0])
    except Exception:  # noqa: BLE001
        dc = float("nan")

    n_min = sys.nstates
    try:
        n_min = minimal(sys).nstates
    except StateSpaceError as exc:
        notes.append(str(exc))

    if n_min < sys.nstates:
        hidden = sys.nstates - n_min
        notes.append(
            f"{hidden} state{'s' if hidden != 1 else ''} cannot be seen from "
            f"the transfer function (uncontrollable or unobservable)")

    return StateSpaceInfo(
        sys=sys, n_states=sys.nstates, n_inputs=sys.ninputs,
        n_outputs=sys.noutputs,
        eigenvalues=eigenvalues, modes=modes,
        stable=bool(len(eigenvalues) == 0 or
                    np.all(np.real(eigenvalues) < 0)),
        transmission_zeros=zeros, dc_gain=dc,
        is_minimal=n_min == sys.nstates, n_minimal=n_min, notes=notes,
    )


def _modes(A, B, C, eigenvalues, right) -> list[Mode]:
    """
    Couple each eigenvalue to the input and output.

    The residue of mode *i* in ``C(sI−A)⁻¹B`` is ``(C vᵢ)(wᵢᵀ B)`` where
    ``vᵢ``/``wᵢ`` are the right/left eigenvectors normalised so ``wᵢᵀvᵢ = 1``.
    Its size says how much of the response that mode actually accounts for.
    """
    if len(eigenvalues) == 0:
        return []
    try:
        left = np.linalg.inv(right)          # rows are the left eigenvectors
    except np.linalg.LinAlgError:
        # A defective (non-diagonalisable) A has no eigenvector basis; report
        # the eigenvalues without couplings rather than failing outright.
        left = None

    out: list[Mode] = []
    for i, lam in enumerate(eigenvalues):
        v = right[:, i]
        if left is None:
            in_c = out_c = float("nan")
            residue, scale = complex("nan"), 1.0
        else:
            w = left[i, :]
            in_c = float(np.linalg.norm(w @ B))
            out_c = float(np.linalg.norm(C @ v))
            residue = complex(np.sum((C @ v) * (w @ B)))
            scale = float(np.linalg.norm(C) * np.linalg.norm(v)
                          * np.linalg.norm(w) * np.linalg.norm(B))
        multiplicity = int(np.sum(
            np.abs(eigenvalues - lam) <= 1e-9 * abs(lam)
            + 1e-12 * np.abs(eigenvalues).max()))
        out.append(Mode(
            eigenvalue=complex(lam), eigenvector=v,
            info=pole_info(complex(lam)),
            input_coupling=in_c, output_coupling=out_c,
            residue=residue, multiplicity=multiplicity,
            residue_scale=scale,
        ))
    return out


# ──────────────────────────────────────────────────────────────
#  Per-mode response decomposition
# ──────────────────────────────────────────────────────────────

def modal_response(sys: ctl.StateSpace, t: np.ndarray,
                   x0: np.ndarray | None = None) -> dict[str, np.ndarray]:
    """
    Split the free response into one curve per mode.

    Returns ``{"total": y, "mode 0": y₀, …}`` where the modes sum to the
    total. Seeing which mode carries the slow tail is the fastest way to know
    which eigenvalue to move.
    """
    A = np.atleast_2d(np.asarray(sys.A, dtype=float))
    C = np.atleast_2d(np.asarray(sys.C, dtype=float))
    n = A.shape[0]
    if n == 0:
        return {"total": np.zeros_like(t)}

    if x0 is None:
        x0 = np.ones(n)
    x0 = np.asarray(x0, dtype=float).ravel()

    eigenvalues, right = np.linalg.eig(A)
    try:
        coeffs = np.linalg.solve(right, x0)
    except np.linalg.LinAlgError as exc:
        raise StateSpaceError(
            "A is defective (it has no eigenvector basis), so the response "
            "cannot be split into independent modes"
        ) from exc

    out: dict[str, np.ndarray] = {}
    total = np.zeros_like(t, dtype=float)
    for i, lam in enumerate(eigenvalues):
        contribution = np.real((C @ right[:, i]) * coeffs[i] *
                               np.exp(lam * t)).ravel()
        out[f"mode {i}  (λ={_fmt(lam)})"] = contribution
        total = total + contribution
    out["total"] = total
    return out


def _fmt(z: complex) -> str:
    if abs(z.imag) < 1e-10:
        return f"{z.real:.4g}"
    sign = "+" if z.imag >= 0 else "−"
    return f"{z.real:.3g}{sign}{abs(z.imag):.3g}j"
