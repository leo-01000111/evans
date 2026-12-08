"""MATLAB code coloured at build time, by Pygments' lexer.

Only five kinds get a class (keyword, function, string, number, comment);
everything else stays plain text, so the HTML stays small. The colours are
in site.css, from the design tokens, so Day and Night both follow.
"""
from __future__ import annotations

from html import escape

from pygments.lexers import MatlabLexer
from pygments.token import Comment, Keyword, Name, Number, String

_KINDS = ((Comment, "hl-c"), (String, "hl-s"), (Number, "hl-n"),
          (Keyword, "hl-k"), (Name.Builtin, "hl-f"))


def _kind(token) -> str:
    for parent, cls in _KINDS:
        if token in parent:
            return cls
    return ""


def matlab(code: str) -> str:
    """``code`` as HTML for inside a ``<code>``: escaped, kinds in spans."""
    out: list[str] = []
    for token, text in MatlabLexer().get_tokens(code):
        cls = _kind(token)
        # Pygments ends the text with a newline the code did not have.
        out.append(f'<span class="{cls}">{escape(text, quote=False)}</span>'
                   if cls and text.strip() else escape(text, quote=False))
    return "".join(out).rstrip("\n")
