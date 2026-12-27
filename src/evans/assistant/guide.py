"""
What Cedric is told about Evans itself: how a command changes what is on the
screen, and the help pages that fit the question.

The model knows MATLAB from its training but not which commands Evans has, nor
that the loop and the diagram in front of the user can be changed from the
console. Only the syntax and the first sentence of a page go along, and only
of the few that fit, so this stays a few hundred tokens. None of it is the
user's.
"""

from __future__ import annotations

import functools
import math
import re

from .. import help as pages
from .context import Context

#: How many help pages go with a question.
MAX_PAGES = 4

ACTIONS = {
    "loop": """\
Commands that change or read this loop (each is one undo step):
arch.set_block('K1', pid(2, 1, 0))    also 'K2', 'G', 'H'; any tf, zpk or pid
L = arch.block_tf('K1')*arch.block_tf('K2')*arch.block_tf('G')*arch.block_tf('H')
margin(L), stepinfo(feedback(L, 1)), rlocus(L), bode(L)""",
    "model": """\
Commands that change or run this diagram (each is one undo step; use the \
names and parameters listed above):
set_param([gcs '/BLOCK'], 'PARAMETER', 'VALUE')
add_block('TYPE', [gcs '/NEW_NAME'], 'PARAMETER', 'VALUE')
add_line(gcs, 'FROM_BLOCK/1', 'TO_BLOCK/1')
delete_block([gcs '/BLOCK'])
out = sim(gcs);""",
}

_WORD = re.compile(r"[a-z][a-z0-9_]+")

#: Words that say nothing about the subject.
_COMMON = frozenset("""
a about after all also am an and any are as at be because before but by can
code could did do does doing done evans for from get give gives go good had
has have help how i if in into is it its just know like loop make me more my
need new no not of on one only or other our out please problem script see
should show so some something still tell than that the their them then there
these they this to try up use using value want was way we what when where
which who why will with work working would wrong you your
""".split())


@functools.lru_cache(maxsize=1)
def _index() -> tuple[dict[str, tuple[str, set[str], set[str]]], dict[str, float]]:
    """Each function page's (name, words of its summary, words of its text),
    and how much a word tells: a rare one more than a common one."""
    table = {}
    seen: dict[str, int] = {}
    for topic in pages.topics():
        page = pages.load(topic)
        if page is None or topic in pages.GUIDES:
            continue
        body = _words(page.text())
        # "ode" means ode45, and nobody asks for ode45 by its number.
        table[topic] = (topic.lower().rstrip("0123456789"),
                        _words(page.summary), body)
        for word in body:
            seen[word] = seen.get(word, 0) + 1
    weight = {w: math.log(len(table) / n) for w, n in seen.items()}
    return table, weight


def _words(text: str) -> set[str]:
    """The telling words of a text, a plural counted as its singular."""
    return {w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss")
            else w for w in _WORD.findall(text.lower())} - _COMMON


def fitting(question: str, code: str = "", limit: int = MAX_PAGES) -> list[str]:
    """The topics that fit a question best, best first. A command named in
    the question counts most, one used in the code next."""
    table, weight = _index()
    asked, used = _words(question), set(_WORD.findall(code.lower()))
    scored = []
    for topic, (name, summary, body) in table.items():
        score = sum(weight.get(w, 0.0) * (1.0 if w in summary else 0.25)
                    for w in asked & body)
        if name in asked:
            score += 8.0
        elif name in used:
            score += 5.0
        if score >= 4.0:
            scored.append((-score, topic))
    return [topic for _score, topic in sorted(scored)[:limit]]


def syntax(topic: str) -> str:
    """The name, the first sentence and the calls of one page."""
    page = pages.load(topic)
    calls = [line.strip() for kind, text in page.section("Syntax")
             if kind == "code" for line in text.splitlines() if line.strip()]
    return "\n".join([f"{topic}: {page.summary}", *(f"  {c}" for c in calls[:6])])


def about(question: str, context: Context) -> str:
    """What to add to the request, or ``""``."""
    code = "" if context.origin == "description" else context.code
    parts = [ACTIONS[context.where]] if context.where in ACTIONS else []
    found = fitting(question, f"{code}\n{context.last_error}")
    if found:
        parts.append("Commands Evans has that may help:\n"
                     + "\n".join(syntax(topic) for topic in found))
    return "\n\n".join(parts)
