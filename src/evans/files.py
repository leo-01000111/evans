"""
Writing a user's file so that a failure cannot damage it.

The new content is written whole beside the target, then swapped in. A full
disk, a crash or a power cut part way leaves the old file as it was.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def replacing(path: str | Path) -> Iterator[Path]:
    """A path to write to, which takes ``path``'s place if all goes well."""
    path = Path(path)
    if path.is_symlink():                # the file it points to, not the link
        path = path.resolve()
    part = path.with_name(path.name + ".part")
    try:
        yield part
        os.replace(part, path)
    finally:
        part.unlink(missing_ok=True)


def write_text(path: str | Path, text: str) -> None:
    """``text`` as UTF-8 to ``path``, whole or not at all."""
    with replacing(path) as part, open(part, "w", encoding="utf-8") as out:
        out.write(text)
        out.flush()
        os.fsync(out.fileno())
