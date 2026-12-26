"""
Links in text Evans did not write: a live script someone sent, a reply from
Cedric. Only web and mail addresses are opened. ``file:`` and the like would
start a program or reach another computer on one click.
"""

from __future__ import annotations

import re

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices, QTextDocument

OPENED = ("http", "https", "mailto")


def open_link(url: QUrl | str) -> bool:
    """Open a web or mail address; anything else is left alone (False)."""
    url = QUrl(url)
    if url.scheme().lower() not in OPENED:
        return False
    return QDesktopServices.openUrl(url)


class _NoFiles(QTextDocument):
    """A document that never fetches a picture or a style sheet."""

    def loadResource(self, kind, name):            # noqa: N802 (Qt API)
        return None


def markdown_html(text: str) -> str:
    """Markdown as HTML for a label, without its pictures or any HTML of its
    own. The body carries no font, so the label's applies."""
    document = _NoFiles()
    document.setMarkdown(text, QTextDocument.MarkdownFeature.MarkdownNoHTML
                         | QTextDocument.MarkdownFeature.MarkdownDialectGitHub)
    html = re.sub(r"<img\b[^>]*>", "", document.toHtml())
    # The link colour of whichever theme was on is not wanted either.
    html = re.sub(r" color:#[0-9a-f]{6};", "", html)
    return re.sub(r"<body\b[^>]*>", "<body>", html)
