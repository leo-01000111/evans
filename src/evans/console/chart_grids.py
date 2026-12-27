"""
The grids that belong to a control chart: M-circles on a Nyquist diagram, the
Nichols chart's contours, and constant damping and frequency on a root locus
or a pole-zero map (``sgrid``, ``zgrid``). Geometry only; the screen and the
export each draw the lines in their own way.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np

from .figures import FigureSpec

#: The closed-loop gains (dB) and phases (°) MATLAB's grids are drawn at.
NYQUIST_DB = (-20, -10, -6, -4, -2, 0, 2, 4, 6, 10, 20)
NICHOLS_DB = (6, 3, 1, 0.5, 0.25, 0, -1, -3, -6, -12, -20, -40)
NICHOLS_DEG = (-1, -5, -10, -20, -30, -45, -60, -90, -120, -150)
DAMPING = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)


@dataclass
class Contour:
    """One line of a grid; ``at`` is where its label goes, None for none."""
    x: np.ndarray
    y: np.ndarray
    label: str = ""
    at: tuple[float, float] | None = None
    #: Where the label sits on ``at``: ``"above"`` or ``"below"``.
    side: str = "above"


def kind_of(spec: FigureSpec) -> str | None:
    """Which grid the figure asks for, or None for the ordinary one."""
    extra = spec.extra
    if str(extra.get("grid", "")).lower() != "on":
        return None
    if spec.kind == "nyquist":
        return "nyquist"
    if extra.get("nichols"):
        return "nichols"
    if extra.get("plane") in ("s", "z"):
        return extra["plane"]
    if spec.kind in ("pzmap", "rlocus"):
        return "z" if extra.get("discrete") else "s"
    return None


def contours(spec: FigureSpec, xlim, ylim) -> list[Contour]:
    """The grid's lines for the part of the plane in view."""
    kind = kind_of(spec)
    if kind is None:
        return []
    xlim, ylim = sorted(map(float, xlim)), sorted(map(float, ylim))
    make = {"nyquist": _nyquist, "nichols": _nichols, "s": _s_plane,
            "z": _z_plane}[kind]
    if kind in ("s", "z"):
        return list(make(spec, xlim, ylim))
    return list(make(xlim, ylim))


def nyquist_radius(spec: FigureSpec) -> float | None:
    """
    How far from the origin to show a Nyquist diagram, or None for all of it.

    A loop with an integrator runs off to infinity, and showing all of the
    curve squeezes what matters, the part near −1, into a point.
    """
    points = [np.hypot(np.asarray(t.x, float), np.asarray(t.y, float))
              for t in spec.traces if len(t.x)]
    if not points:
        return None
    biggest = max(float(np.nanmax(p)) for p in points)
    crossing = 1.0
    for trace in spec.traces:
        x, y = np.asarray(trace.x, float), np.asarray(trace.y, float)
        turns = np.flatnonzero((y[:-1] * y[1:] < 0) & (x[:-1] < 0))
        near = np.abs(x[turns])
        near = near[near < 50]
        crossing = max([crossing, *near])
    radius = 3.0 * crossing
    return radius if biggest > 5 * radius else None


# ── the four grids ─────────────────────────────────────────────────

def _nyquist(xlim, ylim) -> Iterator[Contour]:
    """``|T|`` constant on the Nyquist plane, labelled in dB."""
    from ..core.freqresp import m_circle

    for db in NYQUIST_DB:
        M = 10 ** (db / 20)
        path = m_circle(M) if db else -0.5 + 1j * np.array([-1e3, 1e3])
        # Each circle's top, or for 0 dB the line at the top of the view.
        at = (-M ** 2 / (M ** 2 - 1), abs(M / (M ** 2 - 1))) if db \
            else (-0.5, ylim[1])
        yield Contour(path.real, path.imag, f"{db:g} dB",
                      at if _inside(at, xlim, ylim) else None,
                      "above" if db else "below")


def _nichols(xlim, ylim) -> Iterator[Contour]:
    """
    Closed-loop gain (M) and phase (N) contours, repeated every 360° across
    the phase the data spans.
    """
    from ..core.freqresp import nichols_m_contour, nichols_n_contour

    shifts = range(int(np.floor(xlim[0] / 360.0)),
                   int(np.ceil(xlim[1] / 360.0)) + 1)
    families = [(f"{db:g} dB", nichols_m_contour(10 ** (db / 20)), True)
                for db in NICHOLS_DB]
    families += [(f"{deg:g}°", nichols_n_contour(deg), False)
                 for deg in NICHOLS_DEG]
    placed: list[tuple[float, float]] = []
    for label, pts, is_gain in families:
        if not len(pts):
            continue
        for k in shifts:
            phase, mag = pts[:, 0] + 360.0 * k, pts[:, 1]
            seen = (np.isfinite(mag) & (phase >= xlim[0]) & (phase <= xlim[1])
                    & (mag >= ylim[0]) & (mag <= ylim[1]))
            at = None
            if seen.any():
                # Gain contours are labelled at the top of their crossing of
                # the critical −180°; phase contours all meet there, so at
                # their lowest visible point instead, where they fan out.
                score = np.abs(phase - (360.0 * k - 180.0)) - 1e-9 * mag \
                    if is_gain else mag
                i = int(np.argmin(np.where(seen, score, np.inf)))
                at = _with_room((phase[i], mag[i]), xlim, ylim, placed)
            yield Contour(phase, mag, label, at)


def _s_plane(spec: FigureSpec, xlim, ylim) -> Iterator[Contour]:
    """Rays of constant damping and arcs of constant natural frequency."""
    zetas, omegas = spec.extra.get("damping_grid", (None, None))
    top = max(abs(ylim[0]), abs(ylim[1]))
    left = -xlim[0]
    if left <= 0:
        return
    reach = float(np.hypot(left, top))
    placed: list[tuple[float, float]] = []
    for zeta in DAMPING if zetas is None else zetas:
        zeta = float(zeta)
        if not 0 <= zeta <= 1:
            continue
        ray = np.array([-zeta, np.sqrt(1 - zeta ** 2)])
        # Labelled where the ray leaves the view, a little inside it.
        ends = [side / part for side, part in
                ((left, zeta), (ylim[1], ray[1])) if part > 1e-9 and side > 0]
        at = _with_room(tuple(ray * 0.93 * min(ends)), xlim, ylim, placed) \
            if ends else None
        for sign in (1, -1) if zeta < 1 else (1,):
            yield Contour(np.array([0, ray[0]]) * 20 * reach,
                          np.array([0, sign * ray[1]]) * 20 * reach,
                          f"{zeta:g}", at if sign > 0 else None, "below")
    angle = np.linspace(np.pi / 2, 3 * np.pi / 2, 181)
    for wn in _round_steps(reach) if omegas is None else omegas:
        wn = float(wn)
        if wn <= 0:
            continue
        at = _with_room((-wn, 0.0), xlim, ylim, placed)
        yield Contour(wn * np.cos(angle), wn * np.sin(angle), f"{wn:g}", at)


def _z_plane(spec: FigureSpec, xlim, ylim) -> Iterator[Contour]:
    """The same two families through ``z = e^(sT)``, inside the unit circle."""
    zetas, omegas = spec.extra.get("damping_grid", (None, None))
    placed: list[tuple[float, float]] = []
    turn = np.linspace(0, 2 * np.pi, 361)
    yield Contour(np.cos(turn), np.sin(turn))
    for zeta in DAMPING if zetas is None else zetas:
        zeta = float(zeta)
        if not 0 <= zeta < 1:
            continue
        wd = np.linspace(0, np.pi, 200)             # the damped frequency · T
        z = np.exp(-zeta / np.sqrt(1 - zeta ** 2) * wd + 1j * wd)
        i = 70                                      # about 63°, well apart
        at = _with_room((z[i].real, z[i].imag), xlim, ylim, placed)
        yield Contour(z.real, z.imag, f"{zeta:g}", at)
        yield Contour(z.real, -z.imag)
    given = omegas is not None
    for wn in omegas if given else np.arange(1, 11) / 10 * np.pi:
        damping = np.linspace(0, 1, 100)
        z = np.exp(float(wn) * (-damping + 1j * np.sqrt(1 - damping ** 2)))
        at = _with_room((z[0].real, z[0].imag), xlim, ylim, placed)
        name = f"{float(wn):g}" if given else f"{wn / np.pi:.1f}π/T"
        yield Contour(z.real, z.imag, name, at)
        yield Contour(z.real, -z.imag)


def _round_steps(reach: float) -> list[float]:
    """Four to nine round numbers up to ``reach``."""
    rough = reach / 5
    power = 10.0 ** np.floor(np.log10(rough))
    step = next(m * power for m in (1, 2, 5, 10) if m * power >= rough * 0.8)
    return [round(step * k, 12) for k in range(1, int(reach / step) + 1)]


def _inside(at, xlim, ylim) -> bool:
    return xlim[0] <= at[0] <= xlim[1] and ylim[0] <= at[1] <= ylim[1]


def _with_room(at, xlim, ylim, placed: list) -> tuple[float, float] | None:
    """
    ``at`` when it is in view and away from the labels already placed. Where
    contours crowd in, an unreadable pile helps nobody.
    """
    if not _inside(at, xlim, ylim):
        return None
    spot = ((at[0] - xlim[0]) / (xlim[1] - xlim[0]),
            (at[1] - ylim[0]) / (ylim[1] - ylim[0]))
    if any(abs(spot[0] - u) < 0.06 and abs(spot[1] - v) < 0.035
           for u, v in placed):
        return None
    placed.append(spot)
    return float(at[0]), float(at[1])
