"""
Random plants against answers worked out another way.

Every plant is drawn as poles, zeros and a gain, and the expected value is
computed from those: ``L`` in factored form searched on a dense grid, partial
fractions for the step response, products for the DC gain. Evans gets the
coefficients. Seeded, and small enough to run in seconds.
"""

from __future__ import annotations

import math

import control as ctl
import numpy as np
import pytest
from scipy.optimize import brentq

from evans.core.freqresp import bode, nyquist
from evans.core.margins import loop_margins
from evans.core.statespace import cancel_common, minimal, zeros_of
from evans.core.tf_utils import dc_gain
from evans.core.timeresp import compute_step_metrics, step_response


def roots(rng, n, low, high, unstable=0.0, zeta=(0.05, 0.95)):
    """``n`` roots with sizes from ``10**low`` to ``10**high`` rad/s."""
    out = []
    while len(out) < n:
        w = 10 ** rng.uniform(low, high)
        sign = 1 if rng.random() < unstable else -1
        if n - len(out) > 1 and rng.random() < 0.4:
            z = rng.uniform(*zeta)
            p = w * complex(sign * z, math.sqrt(1 - z * z))
            out += [p, p.conjugate()]
        else:
            out.append(complex(sign * w))
    return out


def product(values) -> float:
    return float(np.real(np.prod(np.asarray(values, dtype=complex))))


def model(zeros, poles, k, dt=0):
    return ctl.tf(np.atleast_1d(k * np.real(np.poly(zeros))),
                  np.real(np.atleast_1d(np.poly(poles))), dt)


def factored(zeros, poles, k):
    def L(x):
        x = np.asarray(x, dtype=complex)[..., None]
        return k * np.prod(x - np.array(zeros, dtype=complex), -1) \
            / np.prod(x - np.array(poles, dtype=complex), -1)
    return L


# ──────────────────────────────────────────────────────────────
#  Margins
# ──────────────────────────────────────────────────────────────

def searched_margins(L, w, at):
    """``(gain margins, [(pm, ω)], distance to −1)`` read off a dense grid."""
    v = L(at(w))
    size, gains, phases = np.log(np.abs(v)), [], []
    for i in np.nonzero((v.imag[:-1] * v.imag[1:] < 0)
                        & (v.real[:-1] < 0) & (v.real[1:] < 0))[0]:
        x = brentq(lambda q: float(L(at(q)).imag), w[i], w[i + 1], rtol=1e-14)
        gains.append(-1 / float(L(at(x)).real))
    for i in np.nonzero(size[:-1] * size[1:] < 0)[0]:
        x = brentq(lambda q: float(np.log(abs(L(at(q))))), w[i], w[i + 1],
                   rtol=1e-14)
        phases.append((math.degrees(np.angle(-L(at(x)))), x))
    return gains, phases, float(np.abs(1 + v).min())


def check_margins(sys, gains, phases, distance):
    found = loop_margins(sys)
    if gains:
        want = min(gains, key=lambda g: abs(math.log(g)))
        assert abs(math.log(found.gm[0])) == pytest.approx(
            abs(math.log(want)), rel=1e-4, abs=1e-6)
    else:
        assert found.gm[0] == math.inf
    if phases:
        assert abs(found.pm[0]) == pytest.approx(
            min(abs(p) for p, _ in phases), abs=1e-3)
        assert found.dm[0] == pytest.approx(
            min(math.radians(p % 360) / w for p, w in phases), rel=1e-4)
    else:
        assert found.pm[0] == math.inf
    assert found.modulus == pytest.approx(distance, rel=1e-3, abs=1e-6)
    # The panes read the same numbers.
    data, curve = bode(sys), nyquist(sys)
    assert (data.pm_deg, data.dm_s) == (found.pm[0], found.dm[0])
    assert curve.modulus_margin == found.modulus
    assert data.gm_dB == curve.gm_dB
    if gains:
        assert 10 ** (data.gm_dB / 20) == pytest.approx(found.gm[0])


@pytest.mark.parametrize("seed", range(30))
def test_continuous_margins(seed):
    rng = np.random.default_rng(seed)
    n = int(rng.integers(1, 9))
    high = 2 if seed % 2 else 4                     # well and badly scaled
    poles = roots(rng, n, -1, high, unstable=0.1)
    zeros = roots(rng, int(rng.integers(0, n)), -1, high, unstable=0.2)
    k = abs(product(poles) / product(zeros)) * 10 ** rng.uniform(-1, 1.5)
    if seed % 3 == 0:
        poles.append(0j)
    L = factored(zeros, poles, k)
    w = np.geomspace(1e-5, 1e9, 200001)
    gains, phases, distance = searched_margins(L, w, lambda x: 1j * x)
    if 0j not in poles and L(0).real < 0:
        gains.append(-1 / float(L(0).real))
    check_margins(model(zeros, poles, k), gains, phases, distance)


@pytest.mark.parametrize("seed", range(30))
def test_discrete_margins(seed):
    rng = np.random.default_rng(100 + seed)
    ts = [0.1, 0.02][seed % 2]
    n = int(rng.integers(1, 6 if ts == 0.1 else 4))
    poles = np.exp(ts * np.array(roots(rng, n, 0, 1.2, unstable=0.1)))
    zeros = np.exp(ts * np.array(roots(rng, int(rng.integers(0, n)), 0, 1.2)))
    k = abs(product(1 - poles) / product(1 - zeros)) * 10 ** rng.uniform(-1, 1)
    if seed % 3 == 0:
        poles = np.append(poles, 1.0)
        k *= ts
    L = factored(zeros, poles, k)
    w = np.unique(np.concatenate([np.geomspace(1e-6, math.pi / ts, 60001),
                                  np.linspace(1e-6, math.pi / ts, 60001)]))
    gains, phases, distance = searched_margins(
        L, w, lambda x: np.exp(1j * np.asarray(x) * ts))
    for z in (-1.0, *([] if 1.0 in poles else [1.0])):
        if L(z).real < 0:
            gains.append(-1 / float(L(z).real))
    check_margins(model(zeros, poles, k, ts), gains, phases, distance)


@pytest.mark.parametrize("seed", range(20))
def test_the_gain_margin_is_where_the_closed_loop_loses_stability(seed):
    """Stable at 0.999 of the margin and unstable at 1.001, or the other way
    round: from the closed-loop poles, with 50 digits."""
    import mpmath as mp

    rng = np.random.default_rng(200 + seed)
    ts = 0.1 if seed % 2 else 0
    n = int(rng.integers(2, 6))
    poles = np.array(roots(rng, n, -0.5, 1))
    k = product(-poles) * 10 ** rng.uniform(-1, 1)
    sys = model([], poles, k)
    if ts:
        sys = ctl.c2d(sys, ts)
    stable = [m for m in loop_margins(sys).gain if m[0] > 0]
    assert ts or n < 3 or stable
    for gm, _w in stable:
        counts = []
        with mp.workdps(50):
            for factor in (0.999, 1.001):
                poly = np.array([mp.mpf(float(c)) for c in sys.den[0][0]])
                num = [mp.mpf(float(c)) * gm * factor for c in sys.num[0][0]]
                poly[len(poly) - len(num):] += num
                found = mp.polyroots(list(poly), maxsteps=500, extraprec=300)
                counts.append(sum(1 for r in found if (
                    abs(r) > 1 if ts else mp.re(r) > 0)))
        assert counts[0] != counts[1]


# ──────────────────────────────────────────────────────────────
#  DC gain
# ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("ts, n", [(1e-3, 3), (1e-3, 4), (1e-3, 5), (1e-4, 3)])
def test_dc_gain_at_a_fast_sample_rate(ts, n):
    poles = -np.arange(1.0, n + 1)
    G = ctl.c2d(ctl.tf([3 * product(-poles)], np.poly(poles)), ts)
    # den(1) keeps as many digits as n poles this close to 1 leave it.
    left = np.finfo(float).eps * 2 ** n / product(-poles * ts)
    assert dc_gain(G) == pytest.approx(3.0, rel=max(4 * left, 1e-9))
    held = ctl.tf(np.array([1.0]), np.poly([*poles, 0.0]))
    assert dc_gain(ctl.c2d(held, 1e-2)) == math.inf


@pytest.mark.parametrize("seed", range(20))
def test_dc_gain_of_any_scale(seed):
    rng = np.random.default_rng(300 + seed)
    low = rng.uniform(-6, 3)
    poles = roots(rng, int(rng.integers(1, 9)), low, low + 3)
    zeros = roots(rng, int(rng.integers(0, len(poles))), low, low + 3)
    k = 10 ** rng.uniform(-6, 6)
    want = k * product(-np.array(zeros)) / product(-np.array(poles))
    assert dc_gain(model(zeros, poles, k)) == pytest.approx(want, rel=1e-9)
    assert dc_gain(model(zeros, [*poles, 0], k)) == math.inf * np.sign(want)


# ──────────────────────────────────────────────────────────────
#  Step response
# ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("seed", range(25))
def test_step_metrics(seed):
    """Partial fractions: ``y(t) = L(0) + Σ (rᵢ/pᵢ)·exp(pᵢt)``."""
    rng = np.random.default_rng(400 + seed)
    n = int(rng.integers(2, 7))
    poles = np.array(roots(rng, n, -1, 1 if seed % 2 else 3))
    zeros = np.array(roots(rng, int(rng.integers(0, n - 1)), -1,
                           1 if seed % 2 else 3), dtype=complex)
    k = product(-poles) / product(-zeros)
    parts = np.array([k * np.prod(p - zeros)
                      / np.prod(p - np.delete(poles, i)) / p
                      for i, p in enumerate(poles)])
    end = 40 / np.min(np.abs(poles.real))
    t = np.concatenate([[0], np.geomspace(1e-7, end, 200001)])
    t = np.union1d(t, np.linspace(0, end, 200001))
    y = 1 + np.real(np.exp(np.outer(t, poles)) @ parts)

    m = compute_step_metrics(step_response(model(zeros, poles, k)))
    assert m.y_inf == pytest.approx(1.0, rel=1e-8)
    assert m.Mp_pct == pytest.approx(max(0, 100 * (y.max() - 1)),
                                     rel=5e-3, abs=0.1)
    rise = t[np.argmax(y >= 0.9)] - t[np.argmax(y >= 0.1)]
    assert m.tr_1090 == pytest.approx(rise, rel=5e-3)
    outside = np.nonzero(np.abs(y - 1) > 0.02)[0][-1]
    # A swing that only just reaches 2 % makes the time jump: judge the band.
    late = np.abs(y[t > m.ts_2pct * 1.002] - 1).max(initial=0)
    before = np.abs(y[(t > m.ts_2pct * 0.99) & (t < m.ts_2pct)] - 1).max()
    assert late <= 0.0201 and before >= 0.0199, (m.ts_2pct, t[outside])


# ──────────────────────────────────────────────────────────────
#  Minimal realisations and zeros
# ──────────────────────────────────────────────────────────────

def moved(found, want) -> float:
    return float(np.max(np.abs(found - want) / np.abs(want)))


@pytest.mark.parametrize("seed", range(40))
def test_minreal_keeps_the_plant_and_drops_what_cancels(seed):
    rng = np.random.default_rng(500 + seed)
    high = [1, 3, 5][seed % 3]
    n = int(rng.integers(1, 7))
    poles = roots(rng, n, 0, high)
    zeros = roots(rng, int(rng.integers(0, n)), 0, high)
    extra = roots(rng, 2, 0, high) if seed % 2 else []
    k = product(poles) / product(zeros) * 10 ** rng.uniform(-10, 6)
    G = model(zeros + extra, poles + extra, k)
    w = 1j * np.geomspace(1e-2, 1e6, 200)
    want = factored(zeros, poles, k)(w)

    T = cancel_common(G)
    assert len(T.den[0][0]) - 1 == n
    assert moved(T(w), want) < 1e-6
    S = minimal(ctl.ss(G))
    assert n <= S.nstates <= n + len(extra)
    response = np.array([(S.C @ np.linalg.solve(
        s * np.eye(S.nstates) - S.A, S.B) + S.D)[0, 0] for s in w])
    assert np.max(np.abs(response - want)) < 1e-5 * np.abs(want).max()


@pytest.mark.parametrize("seed", range(20))
def test_minimal_finds_the_hidden_states(seed):
    """States that are not driven, or not seen, beside a minimal model, all
    in other coordinates."""
    rng = np.random.default_rng(600 + seed)
    n, hidden = int(rng.integers(1, 5)), int(rng.integers(1, 4))
    size = n + hidden
    poles = -10 ** rng.uniform(0, 2, size)
    b, c = np.ones(size), np.ones(size)
    for i in range(n, size):
        (b if rng.random() < 0.5 else c)[i] = 0
    Q = np.linalg.qr(rng.normal(size=(size, size)))[0]
    S = minimal(ctl.ss(Q @ np.diag(poles) @ Q.T, Q @ b[:, None],
                       c[None, :] @ Q.T, 0))
    assert S.nstates == n
    assert np.sort(np.linalg.eigvals(S.A).real) == pytest.approx(
        np.sort(poles[:n]), rel=1e-6)


@pytest.mark.parametrize("seed", range(20))
def test_zeros_of_a_non_square_model(seed):
    """At a zero, and only there, ``[A − sI, B; C, D]`` loses rank. One input
    seen through two combinations keeps the zeros of the single loop."""
    rng = np.random.default_rng(700 + seed)
    n = int(rng.integers(2, 7))
    zeros = roots(rng, int(rng.integers(1, n)), -1, 1, unstable=0.3)
    one = ctl.ss(model(zeros, roots(rng, n, -1, 1), 5.0))
    mix = rng.normal(size=(2, 1))
    Q = np.eye(n) if seed % 2 else np.linalg.qr(rng.normal(size=(n, n)))[0]
    A, B, C = Q @ one.A @ Q.T, Q @ one.B, one.C @ Q.T
    for sys in (ctl.ss(A, B, mix @ C, 0), ctl.ss(A, B @ mix.T, C, 0)):
        found = zeros_of(sys)
        assert len(found) == len(zeros)
        for z in zeros:
            assert np.min(np.abs(found - z)) < 1e-5 * abs(z)
    # Two unrelated outputs have no zero in common.
    assert len(zeros_of(ctl.ss(A, B, np.vstack([C, rng.normal(size=(1, n))]),
                               0))) == 0
