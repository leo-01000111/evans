"""The classic analysis tabs style themselves only through the design system.

``ui/tabs/*.py`` takes colours from ``theme.tokens()`` / ``role_colour`` and
groups controls in ``design.SectionCard``; none sets its own stylesheet, writes a
hex colour or uses a ``QGroupBox``. No allow-list is needed.
"""

import re
from pathlib import Path

import evans.ui.tabs as tabs_pkg

FILES = sorted(Path(tabs_pkg.__file__).parent.glob("*.py"))


def test_tabs_found():
    assert len(FILES) >= 7


def test_no_tab_styles_itself():
    bad = []
    for f in FILES:
        text = f.read_text(encoding="utf-8")
        for pat in (r"setStyleSheet", r"QGroupBox", r"#[0-9a-fA-F]{3,8}\b",
                    r"QColor\(\s*\d", r"rgba?\("):
            if re.search(pat, text):
                bad.append((f.name, pat))
    assert not bad, bad
