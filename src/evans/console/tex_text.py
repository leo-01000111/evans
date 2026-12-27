r"""
The TeX of plot labels: ``'\alpha (rad)'``, ``'x_1'``, ``'e^{-t}'``.

A script's own text for a title, a label or a legend is a :class:`Label`: the
string as typed, and how to read it (``'tex'``, the default, ``'latex'`` or
``'none'``). Text Evans writes itself is an ordinary string and is never read
as TeX, so a system called ``G_1`` keeps its name.

:func:`parse` turns a label into runs of text; :func:`html` writes them for the
screen, :func:`mathtext` for matplotlib's exports and :func:`plain` for places
that take no formatting. A label that is not valid TeX, such as a file path,
is shown as typed.
"""

from __future__ import annotations

import functools
import html as _html
from typing import NamedTuple


class Label(str):
    """Text a script gave for a label, with the way to read it."""

    __slots__ = ("interpreter",)

    def __new__(cls, text: str = "", interpreter: str = "tex"):
        self = super().__new__(cls, text)
        self.interpreter = interpreter
        return self

    def __reduce__(self):
        return Label, (str(self), self.interpreter)


def relabel(text: str, interpreter: str) -> Label:
    """The same text, read another way."""
    word = interpreter.lower()
    if word not in ("tex", "latex", "none"):
        raise ValueError("The interpreter is 'tex', 'latex' or 'none'.")
    return Label(str(text), word)


class Run(NamedTuple):
    text: str
    level: str = ""             # "", "sub" or "sup"
    bold: bool = False
    italic: bool = False


_GREEK = dict(zip(
    "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi "
    "pi rho sigma tau upsilon phi chi psi omega Gamma Delta Theta Lambda Xi Pi "
    "Sigma Upsilon Phi Psi Omega vartheta varsigma varphi varrho varpi "
    "varepsilon".split(),
    "αβγδεζηθικλμνξπρστυφχψωΓΔΘΛΞΠΣΥΦΨΩϑςϕϱϖε", strict=True))

SYMBOLS = {
    **_GREEK,
    "infty": "∞", "pm": "±", "mp": "∓", "times": "×", "div": "÷",
    "cdot": "·", "cdots": "⋯", "ldots": "…", "circ": "°", "bullet": "•",
    "ast": "∗", "deg": "°", "leq": "≤", "le": "≤", "geq": "≥", "ge": "≥",
    "neq": "≠", "ne": "≠", "approx": "≈", "sim": "∼", "equiv": "≡",
    "cong": "≅", "propto": "∝", "int": "∫", "sum": "∑", "prod": "∏",
    "surd": "√", "partial": "∂", "nabla": "∇", "Re": "ℜ", "Im": "ℑ",
    "leftarrow": "←", "rightarrow": "→", "to": "→", "uparrow": "↑",
    "downarrow": "↓", "leftrightarrow": "↔", "Leftarrow": "⇐",
    "Rightarrow": "⇒", "Leftrightarrow": "⇔", "in": "∈", "notin": "∉",
    "subset": "⊂", "supset": "⊃", "subseteq": "⊆", "supseteq": "⊇",
    "cup": "∪", "cap": "∩", "forall": "∀", "exists": "∃", "neg": "¬",
    "wedge": "∧", "vee": "∨", "oplus": "⊕", "otimes": "⊗", "perp": "⊥",
    "angle": "∠", "mid": "|", "prime": "′", "aleph": "ℵ", "emptyset": "∅",
    "langle": "⟨", "rangle": "⟩", "lceil": "⌈", "rceil": "⌉",
    "lfloor": "⌊", "rfloor": "⌋", "clubsuit": "♣", "diamondsuit": "♦",
    "heartsuit": "♥", "spadesuit": "♠", "hbar": "ħ",
    "ell": "ℓ", "quad": "  ", "sin": "sin", "cos": "cos", "tan": "tan",
    "log": "log", "ln": "ln", "exp": "exp", "min": "min", "max": "max",
}
#: Commands that change the text after them, up to the end of the group.
_FACES = {"bf": (True, False), "it": (False, True), "sl": (False, True),
          "rm": (False, False)}
#: LaTeX's commands around one argument.
_AROUND = {"mathrm": (False, False), "text": (False, False),
           "textrm": (False, False), "operatorname": (False, False),
           "mathbf": (True, False), "textbf": (True, False),
           "mathit": (False, True), "textit": (False, True)}
#: Taken with their argument, and not drawn.
_IGNORED = {"fontname", "fontsize", "color"}
_ACCENTS = {"dot": "\u0307", "ddot": "\u0308", "hat": "\u0302",
            "bar": "\u0304", "tilde": "\u0303", "vec": "\u20d7"}


class _NotTex(ValueError):
    """Text that is not TeX: shown as typed."""


class _Reader:
    def __init__(self, text: str, math: bool):
        self.text, self.at, self.math = text, 0, math
        self.runs: list[Run] = []

    def add(self, text: str, level: str, face: tuple[bool, bool]) -> None:
        bold, italic = face
        if self.math and not bold and level == "" and text.isalpha() \
                and len(text) == 1:
            italic = True
        self.runs.append(Run(text, level, bold, italic))

    def group(self, level: str, face, *, nested: bool) -> None:
        """Up to the closing brace, or to the end for the outermost one."""
        text = self.text
        while self.at < len(text):
            c = text[self.at]
            if c == "}":
                if not nested:
                    raise _NotTex
                self.at += 1
                return
            if c in "_^":
                self.at += 1
                self.one("sub" if c == "_" else "sup", face)
            elif c == "\\" and (found := self.face()) is not None:
                face = found
            else:
                self.one(level, face)
        if nested:
            raise _NotTex

    def face(self):
        """The face a ``\\bf`` at this point sets, or None."""
        name = self.name()
        if name[:2] not in _FACES or name in SYMBOLS or name in _AROUND:
            return None
        self.at += 3                    # \\ite^x is an italic e^x
        if self.text[self.at:self.at + 1] == " ":
            self.at += 1
        return _FACES[name[:2]]

    def name(self) -> str:
        end = self.at + 1
        while end < len(self.text) and self.text[end].isascii() \
                and self.text[end].isalpha():
            end += 1
        return self.text[self.at + 1:end]

    def one(self, level: str, face) -> None:
        """One character, command or group."""
        if self.at >= len(self.text):
            raise _NotTex
        c = self.text[self.at]
        if c == "{":
            self.at += 1
            self.group(level, face, nested=True)
        elif c == "\\":
            self.command(level, face)
        elif c in "}_^":
            raise _NotTex
        else:
            self.at += 1
            if not (self.math and c == " "):
                self.add(c, level, face)

    def command(self, level: str, face) -> None:
        name = self.name()
        if not name:
            c = self.text[self.at + 1:self.at + 2]
            if c not in ("\\", "{", "}", "_", "^", "%", "$", "&", "#", " ",
                         ",", ";", ":", "!") or not c:
                raise _NotTex
            self.at += 2
            if c != "!":
                self.add(" " if c in " ,;:" else c, level, face)
            return
        self.at += len(name) + 1
        if name in SYMBOLS:
            self.runs.append(Run(SYMBOLS[name], level, *face))
        elif name in _IGNORED:
            if self.text[self.at:self.at + 1] == "[":
                self.at = self.text.find("]", self.at) + 1 or len(self.text)
            self.argument(level, face)
        elif self.math and name in _AROUND:
            self.math = False
            self.runs += self.argument(level, _AROUND[name])
            self.math = True
        elif self.math and name in ("left", "right"):
            pass
        elif self.math and name in ("frac", "dfrac", "tfrac"):
            for k in range(2):
                part = self.argument(level, face)
                long = sum(len(r.text) for r in part if not r.level) > 1
                self.runs += [*([Run("/", level)] if k else ()),
                              *([Run("(", level)] if long else ()), *part,
                              *([Run(")", level)] if long else ())]
        elif self.math and name == "sqrt":
            self.runs += [Run("√(", level), *self.argument(level, face),
                          Run(")", level)]
        elif self.math and name in _ACCENTS:
            part = self.argument(level, face)
            self.runs += part
            if part:
                last = self.runs.pop()
                self.runs.append(last._replace(text=last.text + _ACCENTS[name]))
        else:
            raise _NotTex

    def argument(self, level: str, face) -> list[Run]:
        outside, self.runs = self.runs, []
        while self.text[self.at:self.at + 1] == " ":
            self.at += 1
        self.one(level, face)
        inside, self.runs = self.runs, outside
        return inside


def _read(text: str, math: bool) -> list[Run]:
    reader = _Reader(text, math)
    reader.group("", (False, False), nested=False)
    return reader.runs


@functools.lru_cache(maxsize=512)
def _parse(text: str, interpreter: str) -> tuple[Run, ...]:
    if interpreter == "none" or not any(c in text for c in "\\_^{}$"):
        return (Run(text),)
    try:
        if interpreter == "latex":
            parts = text.replace("$$", "$").split("$")
            if len(parts) % 2 == 0:
                raise _NotTex
            runs = [r for k, part in enumerate(parts) if part
                    for r in (_read(part, True) if k % 2 else [Run(part)])]
        else:
            runs = _read(text, False)
    except _NotTex:
        return (Run(text),)
    joined: list[Run] = []
    for run in runs:
        if joined and joined[-1][1:] == run[1:]:
            joined[-1] = run._replace(text=joined[-1].text + run.text)
        else:
            joined.append(run)
    return tuple(joined)


def parse(text: str) -> tuple[Run, ...]:
    """The runs of a label; one plain run for text that is not a script's."""
    return _parse(str(text), text.interpreter) if isinstance(text, Label) \
        else (Run(str(text)),)


def plain(text: str) -> str:
    """The label in Unicode, without its formatting: ``x_1`` is ``x_1``."""
    return "".join({"sub": "_", "sup": "^"}.get(r.level, "") + r.text
                   for r in parse(text))


def html(text: str) -> str:
    """The label for a Qt text that reads HTML."""
    out = []
    for run in parse(text):
        s = _html.escape(run.text, quote=False).replace("\n", "<br>")
        for tag, on in (("i", run.italic), ("b", run.bold),
                        (run.level, run.level)):
            if on:
                s = f"<{tag}>{s}</{tag}>"
        out.append(s)
    return "".join(out)


_MATH = {"\\": r"\backslash ", " ": r"\ ", "\n": r"\ ",
         **{c: "\\" + c for c in "{}_^$%#&"}}


def mathtext(text: str) -> str:
    """The label for matplotlib. A dollar sign is a dollar sign."""
    out, script = [], {}

    def close():
        if script:
            out.append("$" + "".join(
                f"{sign}{{{script[level]}}}" for level, sign in
                (("sub", "_"), ("sup", "^")) if level in script) + "$")
            script.clear()

    for run in parse(text):
        if not (run.level or run.bold or run.italic):
            close()
            out.append(run.text.replace("$", r"\$"))
            continue
        face = "mathbf" if run.bold else "mathit" if run.italic \
            else "mathregular"
        inside = f"\\{face}{{{''.join(_MATH.get(c, c) for c in run.text)}}}"
        if run.level:
            if run.level in script and len(script) > 1:
                close()
            script[run.level] = script.get(run.level, "") + inside
        else:
            close()
            out.append(f"${inside}$")
    close()
    return "".join(out)
