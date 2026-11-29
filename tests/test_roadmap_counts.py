"""
docs/ROADMAP.md (the road to 1.0) and docs/ROADMAPv2.md (everything after) count their
own open items: each heading says "N open" and the "At a glance" table repeats the
numbers. Both are written by hand, so this test recounts the `- [ ]` items and fails when
a count has drifted.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

DOCS = Path(__file__).resolve().parents[1] / "docs"
OPEN_ITEM = re.compile(r"^\s*- \[ \]")

#: file -> how many headings must state their count (so a file cannot silently stop doing it)
FILES = {"ROADMAP.md": 1, "ROADMAPv2.md": 8}


def _sections(name: str) -> list[tuple[str, int]]:
    """(heading, open items) for every ## and ### section, own lines only."""
    out: list[tuple[str, int]] = []
    heading, count = None, 0
    for line in (DOCS / name).read_text(encoding="utf-8").splitlines():
        if re.match(r"#{2,3} ", line):
            if heading is not None:
                out.append((heading, count))
            heading, count = line, 0
        elif OPEN_ITEM.match(line):
            count += 1
    if heading is not None:
        out.append((heading, count))
    return out


def _counted(name: str) -> dict[str, int]:
    """Phase heading -> open items, a phase including its ### subsections."""
    totals: dict[str, int] = {}
    phase = None
    for heading, count in _sections(name):
        if heading.startswith("## "):
            phase = heading
            totals[phase] = count
        elif phase is not None:
            totals[phase] += count
    return totals


@pytest.mark.parametrize("name", FILES)
def test_every_phase_heading_states_the_open_count_it_has(name):
    checked = 0
    for heading, actual in _counted(name).items():
        m = re.search(r"(\d+) open", heading)
        if m:
            checked += 1
            assert int(m.group(1)) == actual, f"{heading!r} says {m.group(1)}, found {actual}"
    assert checked >= FILES[name], "phase headings no longer state their counts"


@pytest.mark.parametrize("name", FILES)
def test_the_at_a_glance_table_matches_the_headings(name):
    text = (DOCS / name).read_text(encoding="utf-8")
    glance = text.split("## At a glance", 1)[1].split("\n---", 1)[0]
    table = {n: int(c) for n, c in re.findall(r"^\| (.+?) \| (\d+) \|", glance, re.M)}
    assert len(table) >= FILES[name], "the At a glance table is missing"
    sections = dict(_sections(name))
    totals = _counted(name)
    for row, n in table.items():
        key = re.match(r"Phase (\d+)", row)
        if row == "1.0":
            actual = sections["### What blocks it"]
        else:
            assert key, f"unrecognised row {row!r}"
            actual = next(v for k, v in totals.items() if k.startswith(f"## Phase {key.group(1)} "))
        assert n == actual, f"table says {row!r}: {n}, found {actual}"
    stated = sum(1 for h in totals if re.search(r"(\d+) open", h))
    assert len(table) >= stated, "a phase with a count is missing from the table"
