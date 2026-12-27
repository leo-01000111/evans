"""
Models side by side, and wired together.
========================================
Blocks of a matrix of models (``[G1 G2; G3 G4]``), blocks that share nothing
(``append``), and the closed connection of a set of blocks (``connect``).
"""

from __future__ import annotations

import re
from collections.abc import Sequence

import control as ctl
import numpy as np


def is_model(x) -> bool:
    return isinstance(x, (ctl.StateSpace, ctl.TransferFunction))


def _dt(models) -> object:
    """The sample time the models share."""
    found = [m.dt for m in models if is_model(m) and m.dt is not None]
    known = [dt for dt in found if dt is not True]
    if any((dt == 0) != (found[0] == 0) for dt in found) \
            or any(abs(dt - known[0]) > 1e-12 * abs(known[0]) for dt in known):
        raise ValueError("the models must have the same sample time.")
    return known[0] if known else found[0] if found else 0


def to_state_space(sys, dt=0) -> ctl.StateSpace:
    """``sys`` as a state-space model: a number or a matrix is a gain, and a
    transfer matrix gets one realisation for each of its entries."""
    if isinstance(sys, ctl.StateSpace):
        return sys
    if not isinstance(sys, ctl.TransferFunction):
        return ctl.StateSpace([], [], [], _gain(sys), dt)
    if sys.ninputs == sys.noutputs == 1:
        if not np.any(sys.num[0][0]):
            out = ctl.StateSpace([], [], [], [[0.0]], sys.dt)
        elif len(np.trim_zeros(sys.num[0][0], "f")) > len(np.trim_zeros(sys.den[0][0], "f")):
            raise ValueError("a model with more zeros than poles has no "
                             "state-space form.")
        else:
            out = ctl.ss(sys)
    else:
        out = joined([[ctl.tf(sys.num[i][j], sys.den[i][j], sys.dt)
                       for j in range(sys.ninputs)]
                      for i in range(sys.noutputs)], state_space=True)
    return _named(out, sys.input_labels, sys.output_labels)


def _named(sys, inputs: Sequence[str], outputs: Sequence[str]):
    """``sys`` with these signal names; python-control's defaults are none.
    It keeps names in a dict, so a repeated one would drop a signal: the
    second time it is left out."""
    def labels(letter, names):
        return [f"{letter}[{k}]" if _default(n) or n in names[:k] else n
                for k, n in enumerate(names)]
    sys.input_labels = labels("u", list(inputs))
    sys.output_labels = labels("y", list(outputs))
    return sys


def _gain(x) -> np.ndarray:
    """A number or a matrix as a real gain."""
    a = np.atleast_2d(np.asarray(x))
    if np.iscomplexobj(a) and np.any(a.imag):
        raise ValueError("a gain must be real.")
    return a.real.astype(float)


def _default(name: str) -> bool:
    return not name or re.fullmatch(r"[uyx]\[\d+\]", str(name)) is not None


def _blkdiag(*parts) -> np.ndarray:
    rows, cols = (sum(p.shape[k] for p in parts) for k in (0, 1))
    out, i, j = np.zeros((rows, cols)), 0, 0
    for p in parts:
        out[i:i + p.shape[0], j:j + p.shape[1]] = p
        i, j = i + p.shape[0], j + p.shape[1]
    return out


def _matrices(m: ctl.StateSpace):
    n = m.nstates
    return (np.asarray(m.A, float).reshape(n, n),
            np.asarray(m.B, float).reshape(n, m.ninputs),
            np.asarray(m.C, float).reshape(m.noutputs, n),
            np.asarray(m.D, float).reshape(m.noutputs, m.ninputs))


def append(*systems):
    """The models next to each other, each with its own inputs and outputs."""
    models = [s if is_model(s) else _gain(s) for s in systems]
    sizes = [(m.noutputs, m.ninputs) if is_model(m) else m.shape for m in models]
    rows = [[m if i == j else np.zeros((ny, sizes[j][1]))
             for j in range(len(models))]
            for i, (m, (ny, _)) in enumerate(zip(models, sizes, strict=True))]
    return joined(rows)


def joined(rows: Sequence[Sequence], state_space: bool = False):
    """
    The model whose blocks are ``rows``: models, matrices and numbers. A
    transfer function unless one of the blocks is in state space.
    """
    flat = [x for row in rows for x in row]
    dt = _dt(flat)
    if not state_space and not any(isinstance(x, ctl.StateSpace) for x in flat):
        return _joined_tf(rows, dt)
    above = [_beside([to_state_space(x, dt) for x in row], dt) for row in rows]
    if len({m.ninputs for m in above}) != 1:
        raise ValueError("every row of models must have the same number of inputs.")
    A, B, C, D = zip(*map(_matrices, above), strict=True)
    out = ctl.StateSpace(_blkdiag(*A), np.vstack(B), _blkdiag(*C), np.vstack(D),
                         dt, remove_useless_states=False)
    return _named(out, *_grid_names(rows))


def _beside(models, dt) -> ctl.StateSpace:
    if len({m.noutputs for m in models}) != 1:
        raise ValueError("models side by side must have the same number of outputs.")
    A, B, C, D = zip(*map(_matrices, models), strict=True)
    return ctl.StateSpace(_blkdiag(*A), _blkdiag(*B), np.hstack(C), np.hstack(D),
                          dt, remove_useless_states=False)


def _joined_tf(rows, dt) -> ctl.TransferFunction:
    num, den = [], []
    for row in rows:
        blocks = []
        for x in row:
            if is_model(x):
                blocks.append((x.num, x.den, x.noutputs))
            else:
                gain = _gain(x)
                blocks.append(([[[v] for v in r] for r in gain],
                               [[[1.0] for _ in r] for r in gain], len(gain)))
        if len({b[2] for b in blocks}) != 1:
            raise ValueError("models side by side must have the same number of outputs.")
        for i in range(blocks[0][2]):
            num.append([np.asarray(p, float) for b in blocks for p in b[0][i]])
            den.append([np.asarray(p, float) for b in blocks for p in b[1][i]])
    if len({len(r) for r in num}) != 1:
        raise ValueError("every row of models must have the same number of inputs.")
    return _named(ctl.TransferFunction(num, den, dt), *_grid_names(rows))


def _grid_names(rows) -> tuple[list[str], list[str]]:
    """The names of the joined inputs and outputs: of the first block in each
    column and row that has any."""
    def names(blocks, attr, axis):
        size = 0
        for x in blocks:
            if is_model(x):
                size = x.ninputs if attr == "input_labels" else x.noutputs
                found = list(getattr(x, attr))
                if any(not _default(n) for n in found):
                    return ["" if _default(n) else n for n in found]
            else:
                size = np.atleast_2d(np.asarray(x)).shape[axis]
        return [""] * size

    first = len(rows[0])
    inputs = [n for j in range(first) for n in
              names([r[j] for r in rows if len(r) == first], "input_labels", 1)]
    outputs = [n for r in rows for n in names(r, "output_labels", 0)]
    return inputs, outputs


def closed(sys, wiring: np.ndarray, entry: np.ndarray,
           outputs: Sequence[int]) -> ctl.StateSpace:
    """
    ``sys`` with its outputs fed back to its own inputs: each input is
    ``wiring @ y + entry @ r``. ``outputs`` picks the outputs to keep.
    """
    m = to_state_space(sys)
    A, B, C, D = _matrices(m)
    K, E = np.asarray(wiring, float), np.asarray(entry, float)
    loop = np.eye(m.ninputs) - K @ D
    if np.linalg.cond(loop) > 1e14:
        raise ValueError("the connection has an algebraic loop with no solution.")
    W = np.linalg.inv(loop)
    keep = list(outputs)
    out = ctl.StateSpace(A + B @ W @ K @ C, B @ W @ E,
                         (C + D @ W @ K @ C)[keep], (D @ W @ E)[keep], m.dt,
                         remove_useless_states=False)
    return out


def by_index(sys, Q, inputs, outputs) -> ctl.StateSpace:
    """``connect(sys, Q, inputs, outputs)``: each row of ``Q`` is an input
    and the outputs that feed it, negative for a minus sign, from 1."""
    m = to_state_space(sys)
    K = np.zeros((m.ninputs, m.noutputs))
    for row in np.atleast_2d(np.asarray(Q, float)).astype(int) if np.size(Q) else []:
        target, sources = row[0], [v for v in row[1:] if v]
        if not target:
            continue
        if not 1 <= target <= m.ninputs or any(
                not 1 <= abs(v) <= m.noutputs for v in sources):
            raise ValueError(f"the model has {m.ninputs} inputs and "
                             f"{m.noutputs} outputs, and Q names one it does "
                             f"not have.")
        for v in sources:
            K[target - 1, abs(v) - 1] += np.sign(v)
    ins, outs = (np.asarray(v, float).reshape(-1).astype(int) for v in (inputs, outputs))
    if np.any((ins < 1) | (ins > m.ninputs)) or np.any((outs < 1) | (outs > m.noutputs)):
        raise ValueError(f"the model has {m.ninputs} inputs and {m.noutputs} outputs.")
    out = closed(m, K, np.eye(m.ninputs)[:, ins - 1], outs - 1)
    return _named(out, [m.input_labels[k - 1] for k in ins],
                  [m.output_labels[k - 1] for k in outs])


def by_name(systems, inputs: Sequence[str], outputs: Sequence[str]) -> ctl.StateSpace:
    """``connect(sys1, sys2, ..., inputs, outputs)``: signals with the same
    name are the same wire."""
    whole = to_state_space(append(*(to_state_space(s, _dt(systems)) for s in systems)))
    # From the blocks: one signal may feed several of them.
    ins = [n for s in systems for n in s.input_labels]
    outs = [n for s in systems for n in s.output_labels]
    if any(_default(n) for n in (*ins, *outs)):
        raise ValueError("every block needs names for its inputs and outputs, "
                         "such as G.InputName = 'u' and G.OutputName = 'y'.")
    twice = next((n for n in outs if outs.count(n) > 1), None)
    if twice:
        raise ValueError(f"two blocks have an output called '{twice}'.")
    for name in inputs:
        if name not in ins:
            raise ValueError(f"no block has an input called '{name}'.")
    for name in outputs:
        if name not in outs:
            raise ValueError(f"no block has an output called '{name}'.")
    K = np.array([[float(i == o) for o in outs] for i in ins])
    E = np.array([[float(i == r) for r in inputs] for i in ins])
    out = closed(whole, K, E.reshape(len(ins), len(inputs)),
                 [outs.index(n) for n in outputs])
    return _named(out, inputs, outputs)


def sum_block(formula: str) -> ctl.StateSpace:
    """``e = r - y`` as a gain with those signal names."""
    left, equals, right = formula.partition("=")
    name = r"[A-Za-z][\w.]*(?:\(\d+\))?"
    if not equals or not re.fullmatch(rf"\s*{name}\s*", left) or not re.fullmatch(
            rf"\s*[+-]?\s*{name}\s*(?:[+-]\s*{name}\s*)*", right):
        raise ValueError(f"'{formula.strip()}' is not a sum of signals, such "
                         f"as 'e = r - y'.")
    terms = re.findall(rf"([+-]?)\s*({name})", right)
    gain: dict[str, float] = {}
    for sign, signal in terms:             # e = r + r takes r once, twice as large
        gain[signal] = gain.get(signal, 0.0) + (-1.0 if sign == "-" else 1.0)
    return _named(ctl.StateSpace([], [], [], [list(gain.values())], None),
                  list(gain), [left.strip()])


# ──────────────────────────────────────────────────────────────
#  Matrices of transfer functions
# ──────────────────────────────────────────────────────────────

def is_transfer_matrix(sys) -> bool:
    return isinstance(sys, ctl.TransferFunction) and sys.ninputs * sys.noutputs > 1


def realised(sys):
    """A transfer matrix as its smallest state-space model, in which its
    poles and zeros have their true multiplicity. Anything else as it is."""
    from .statespace import minimal
    if not is_transfer_matrix(sys):
        return sys
    A, B, C, D = _matrices(to_state_space(sys))
    left, right = _alike(sys)
    small = minimal(ctl.StateSpace(A, B * right, C * left[:, None],
                                   D * right * left[:, None], sys.dt,
                                   remove_useless_states=False))
    A, B, C, D = _matrices(small)
    return _named(ctl.StateSpace(A, B / right, C / left[:, None],
                                 D / right / left[:, None], sys.dt,
                                 remove_useless_states=False),
                  sys.input_labels, sys.output_labels)


def _alike(sys) -> tuple[np.ndarray, np.ndarray]:
    """Factors for the outputs and the inputs, powers of two, that bring the
    entries to a like size: micrometres beside pascals."""
    size = np.array([[np.max(np.abs(sys.num[i][j])) / np.max(np.abs(sys.den[i][j]))
                      for j in range(sys.ninputs)] for i in range(sys.noutputs)])
    left, right = np.ones(sys.noutputs), np.ones(sys.ninputs)

    def step(peaks):
        return np.array([2.0 ** -round(np.log2(v)) if v else 1.0 for v in peaks])
    for _ in range(3):
        left *= step(np.max(size * left[:, None] * right, axis=1))
        right *= step(np.max(size * left[:, None] * right, axis=0))
    return left, right


def each_entry(change, sys) -> ctl.TransferFunction:
    """The transfer matrix whose entries are ``change(entry)``."""
    rows = [[change(sys[i, j]) for j in range(sys.ninputs)]
            for i in range(sys.noutputs)]
    out = ctl.tf([[np.asarray(g.num[0][0], float) for g in row] for row in rows],
                 [[np.asarray(g.den[0][0], float) for g in row] for row in rows],
                 rows[0][0].dt)
    return _named(out, sys.input_labels, sys.output_labels)


def transfer_matrix(sys: ctl.StateSpace) -> ctl.TransferFunction:
    """A state-space model as transfer functions, each of its own order."""
    from .statespace import minimal
    from .tf_utils import ss_to_tf
    rows = [[ss_to_tf(minimal(sys[i, j])) for j in range(sys.ninputs)]
            for i in range(sys.noutputs)]
    out = ctl.tf([[g.num[0][0] for g in row] for row in rows],
                 [[g.den[0][0] for g in row] for row in rows], sys.dt)
    return _named(out, sys.input_labels, sys.output_labels)


def inverse(sys: ctl.TransferFunction) -> ctl.TransferFunction:
    """The inverse of a square transfer matrix, by cofactors: the inverse of
    a strictly proper one has more zeros than poles, which state space cannot
    hold."""
    from .statespace import cancel_common
    n = sys.ninputs
    entry = [[sys[i, j] for j in range(n)] for i in range(n)]

    def tidy(g):
        return cancel_common(g) if np.any(g.num[0][0]) else ctl.tf([0.0], [1.0], sys.dt)

    def det(m):
        if len(m) == 1:
            return m[0][0]
        total = ctl.tf([0.0], [1.0], sys.dt)
        for j, g in enumerate(m[0]):
            if np.any(g.num[0][0]):
                minor = [[row[k] for k in range(len(m)) if k != j] for row in m[1:]]
                total = tidy(total + (-1) ** j * g * det(minor))
        return total

    whole = det(entry)
    if not np.any(whole.num[0][0]):
        raise ValueError("the determinant of the model is zero.")
    rows = [[tidy((-1) ** (i + j) * det(
        [[entry[r][c] for c in range(n) if c != i] for r in range(n) if r != j]) / whole)
        for j in range(n)] for i in range(n)] if n > 1 else [[1 / whole]]
    out = ctl.tf([[g.num[0][0] for g in row] for row in rows],
                 [[g.den[0][0] for g in row] for row in rows], sys.dt)
    return _named(out, sys.output_labels, sys.input_labels)
