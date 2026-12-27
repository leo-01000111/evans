"""
Reading ``.m`` files.

MATLAB before R2020a saved them in the system's code page, on a Western
Windows cp1252, so an accented comment in an older course script is not
UTF-8. Qt-free. Writing is always UTF-8, by whoever saves.
"""

from __future__ import annotations

import codecs
import os

#: Control bytes a text file may hold: tab, newlines, form feed, the DOS
#: end-of-file mark and the escape of terminal colours.
_TEXT_CONTROLS = frozenset(b"\t\n\v\f\r\x1a\x1b")


def _as_windows(error: UnicodeError) -> tuple[str, int]:
    """The five bytes cp1252 leaves undefined, as Windows reads them."""
    bad = error.object[error.start:error.end]
    return bad.decode("latin-1"), error.end


codecs.register_error("evans-windows", _as_windows)


def _is_binary(raw: bytes) -> bool:
    if b"\0" in raw:
        return True
    controls = sum(1 for byte in raw if byte < 32 and byte not in _TEXT_CONTROLS)
    return controls * 20 > len(raw)


def decode_m(raw: bytes) -> str:
    """
    The text of an ``.m`` file: UTF-8, with or without a BOM, UTF-16 with
    one, else cp1252,
    with ``\\n`` newlines. A binary file raises :class:`UnicodeDecodeError`.
    """
    if raw[:2] in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE):
        # Windows tools write these ("Unicode" in Notepad); the mark says
        # which way round, so nothing is guessed.
        return raw.decode("utf-16").replace("\r\n", "\n").replace("\r", "\n")
    if _is_binary(raw):
        raise UnicodeDecodeError("utf-8", raw, 0, 1, "not a text file")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="evans-windows")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def read_m(path: str | os.PathLike) -> str:
    """:func:`decode_m` of the file at ``path``."""
    with open(path, "rb") as handle:
        return decode_m(handle.read())
