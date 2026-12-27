"""
How the results of Evans's own analysis commands print: a Routh table as a
table, tuned gains as a struct, not as the Python record that holds them.
"""

from __future__ import annotations

from dataclasses import fields, is_dataclass

from ..core.discrete import JuryResult
from ..core.stability import RouthResult


def is_record(value) -> bool:
    """A result of :mod:`evans.core`, or the plain dict some commands
    return. A simulation's result and a model describe themselves."""
    return type(value) is dict or (
        is_dataclass(value) and not isinstance(value, type)
        and type(value).__module__.startswith("evans.core."))


def record_text(value) -> str:
    if isinstance(value, RouthResult):
        return _routh(value)
    if isinstance(value, JuryResult):
        return _jury(value)
    from .matlab_runtime import Struct
    if type(value) is dict:
        return repr(Struct({str(k): v for k, v in value.items()}))
    return repr(Struct({f.name: getattr(value, f.name)
                        for f in fields(value)}))


def _cell(x) -> str:
    try:
        return f"{float(x):.5g}"
    except (TypeError, ValueError):             # it holds the free gain
        return str(x)


def _rows(heads: list[str], table: list[list]) -> list[str]:
    cells = [[_cell(x) for x in row] for row in table]
    width = max((len(c) for row in cells for c in row), default=0)
    lead = max(map(len, heads), default=0)
    return [f"{head:<{lead}}" + "".join(f"   {c:>{width}}" for c in row)
            for head, row in zip(heads, cells, strict=True)]


def _roots(n: int) -> str:
    return f"{n} root" if n == 1 else f"{n} roots"


def _routh(r: RouthResult) -> str:
    n = len(r.table) - 1
    lines = _rows([f"s^{n - i}" for i in range(n + 1)], r.table)
    if r.is_symbolic:
        verdict = f"Stable for: {r.K_stable_range}"
    elif r.stable:
        verdict = "Stable: every root is in the left half-plane."
    else:
        where = []
        if r.n_rhp_poles:
            where.append(f"{_roots(r.n_rhp_poles)} in the right half-plane")
        if r.n_jw_poles:
            where.append(f"{_roots(r.n_jw_poles)} on the imaginary axis")
        verdict = "Not stable: " + (", ".join(where) or r.K_stable_range) + "."
    return "\n".join([*lines, "", verdict])


def _jury(r: JuryResult) -> str:
    lines = _rows(["" for _ in r.table], r.table)
    checks = [f"{'yes' if passed else 'NO ':<3}   {text}"
              for text, passed, _value in r.conditions]
    verdict = ("Stable: every root is inside the unit circle." if r.stable
               else f"Not stable: {_roots(r.n_outside)} on or outside the "
                    f"unit circle.")
    notes = [n[:1].upper() + n[1:] + "." for n in r.notes]
    return "\n".join([*(line[3:] for line in lines), "", *checks, "", verdict,
                      *notes])
