"""
The generated pages: console commands and simulator blocks.
===========================================================
Each page is read out of the code that defines it — the console's ``_GROUPS``
and the commands' docstrings, the block registry and each block's
``params_spec`` — so the site cannot describe a command or block that does
not exist, or miss one that does.
"""

from __future__ import annotations

import html
import re
from pathlib import Path

#: Sphinx roles (``:mod:`x```) that plain docutils does not know: read as literals.
_ROLE = re.compile(r":[a-z]+:`~?([^`]+)`")
_LITERAL = re.compile(r'<span class="docutils literal">(.*?)</span>', re.S)
_DOCUTILS = {"report_level": 5, "halt_level": 5, "doctitle_xform": False,
             "initial_header_level": 4, "embed_stylesheet": False}


def esc(text) -> str:
    return html.escape(str(text), quote=True)


def rst(text: str, prefix: str = "") -> str:
    """
    reStructuredText (a docstring, a block's description) as HTML, by
    docutils. Single backticks are code, as in the docstrings; Sphinx roles
    become literals; ids get ``prefix`` so two entries never share one.
    """
    from docutils.core import publish_parts
    source = ".. default-role:: literal\n\n" + _ROLE.sub(r"``\1``", text)
    body = publish_parts(source, writer="html5",
                         settings_overrides={**_DOCUTILS, "id_prefix": prefix}).get("body", "")
    return _LITERAL.sub(r"<code>\1</code>", body).strip()


def inline(text: str) -> str:
    """One line of reStructuredText as HTML, without its paragraph."""
    body = rst(text)
    if body.startswith("<p>") and body.endswith("</p>") and body.count("<p>") == 1:
        return body[3:-4]
    return body


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _card(title: str, body: str, anchor: str = "", searched: bool = True) -> str:
    ident = f' id="{anchor}"' if anchor else ""
    ignore = "" if searched else " data-pagefind-ignore"
    return (f'<section class="proj-section"{ident}{ignore}><div class="card prose">'
            f"<h2>{esc(title)}</h2>\n{body}\n</div></section>")


def _hero(title: str, what: str = "", by: str = "name or word") -> str:
    """The page title; with ``what``, a filter box under it (shown by site.js)."""
    box = (f'<div class="ref-filter" hidden data-pagefind-ignore><input type="search" placeholder="Filter {esc(what)}'
           f' by {by}" aria-label="Filter {esc(what)}" autocomplete="off" spellcheck="false" />'
           f'<span class="ref-filter__count" aria-live="polite"></span></div>'
           if what else "")
    return f'<section class="proj-hero"><h1>{esc(title)}</h1>{box}</section>'


def _page(name: str):
    """A command's help page, read by the help system's own loader, the one
    tests/test_help.py runs every example through."""
    from evans import help as pages
    return pages.load(name)


def _example(name: str, code: str, plotted: bool) -> str:
    """The example as a code block, and a slot for the plot it draws, which
    site.js fills from assets/plots/ as it scrolls into view."""
    if not code:
        return ""
    plot = (f'<div class="ref__plot" data-plot="assets/plots/{esc(name)}.svg"></div>'
            if plotted else "")
    return f'<pre><code class="language-matlab">{esc(code)}</code></pre>{plot}'


# ──────────────────────────────────────────────────────────────
#  Console commands
# ──────────────────────────────────────────────────────────────

def command_groups() -> dict[str, list[tuple[str, object]]]:
    from evans.console import api
    return {group: [(name, getattr(api, name)) for name in names]
            for group, names in api._GROUPS.items()}


def commands_page() -> tuple[str, dict]:
    groups = command_groups()
    count = sum(len(v) for v in groups.values())
    index = "".join(
        f"<dt>{esc(group)}</dt><dd>"
        + "".join(f'<a href="#{esc(name)}">{esc(name)}</a>' for name, _ in names)
        + "</dd>"
        for group, names in groups.items())
    parts = [
        _hero("Console commands", "commands"),
        _card("Index", f'<dl class="ref-index">{index}</dl>', searched=False),
        _card("Always available", (
            "<p>Besides the commands, a session starts with "
            "<code>np</code> (numpy) and <code>ctl</code> (python-control), "
            "<code>s</code>, <code>pi</code>, <code>inf</code> and "
            "<code>j</code>, and numpy's <code>linspace</code>, "
            "<code>logspace</code>, <code>zeros</code>, <code>ones</code>, "
            "<code>eye</code>, <code>roots</code>, <code>poly</code> and "
            "<code>conv</code>. <code>help</code> prints the grouped "
            "list at the prompt.</p>"
            "<pre><code>G = 1/(s^2 + 2*s + 1)\nstepinfo(G)\n"
            "[Gm, Pm, Wcg, Wcp] = margin(G)\nbode(G)</code></pre>")),
    ]
    import plots  # site/plots.py; build.py puts site/ on the path  # pyright: ignore[reportMissingImports]
    found = {name: _page(name) for names in groups.values() for name, _ in names}
    codes = {n: p.examples[0].strip() if p else "" for n, p in found.items()}
    drawn = plots.example_plots({n: c for n, c in codes.items() if c})
    missing = []
    for group, names in groups.items():
        entries = []
        for name, _ in names:
            page = found[name]
            if page is None:
                missing.append(name)
                continue
            calls = "\n".join(text for kind, text in page.section("Syntax") if kind == "code")
            entries.append(
                f'<article class="ref" data-ref="{esc(name)}">'
                f'<h3 class="ref__sig" id="{esc(name)}">{esc(name)}'
                f'<a href="#{esc(name)}" aria-label="Link to {esc(name)}" data-pagefind-ignore>#</a></h3>'
                f'<div class="ref__body">{help_text(page.summary, "help/")}'
                f'<pre class="syntax"><code>{esc(calls)}</code></pre>'
                f'{_example(name, codes[name], name in drawn)}'
                f'<p><a href="help/{esc(name)}.html">All about {esc(name)}</a></p></div></article>')
        parts.append(_card(group, "\n".join(entries), "group-" + _slug(group)))
    return "\n".join(parts), {"commands": count, "undocumented": missing, "plots": drawn}


# ──────────────────────────────────────────────────────────────
#  Help pages
# ──────────────────────────────────────────────────────────────

def help_text(text: str, to: str = "") -> str:
    """A help page's paragraph or list as HTML, with its links under ``to``."""
    from evans.console.live import markup
    linked = re.sub(r"\]\(([^):]+)\)", lambda m: f"]({to}{m[1]}.html)", text)
    return markup.to_html(linked)


def help_index() -> str:
    """Every help page: the guides first, then the commands by subject."""
    from evans import help as pages
    guides = "".join(f'<li><a href="{topic}.html">{esc(pages.load(topic).title)}</a></li>'
                     for topic in pages.GUIDES if topic != pages.HOME)
    rows = "".join(
        f"<dt>{esc(group)}</dt><dd>" + "".join(
            f'<a href="{esc(name)}.html">{esc(name)}</a>' for name in names
            if pages.path(name).is_file()) + "</dd>"
        for group, names in pages.GROUPS.items())
    return "\n".join([
        _hero("Help", "commands", "name"),
        _card("Guides", f"<ul>{guides}</ul>", searched=False),
        _card("Commands", f'<dl class="ref-index">{rows}</dl>', searched=False)])


def help_page(topic: str) -> tuple[str, str, str]:
    """One help page: its title, its summary and its HTML."""
    from evans import help as pages
    page = pages.load(topic)
    parts = []
    for heading, blocks in page.sections:
        body = []
        for kind, text in blocks:
            if kind == "text":
                body.append(help_text(text))
            else:
                look = ' class="language-matlab"' if kind == "example" else ""
                body.append(f"<pre><code{look}>{esc(text)}</code></pre>")
        parts.append(f"<h2>{esc(heading)}</h2>\n" + "\n".join(body))
    group = pages.group_of(topic)
    title = page.title
    summary = re.sub(r"[`*]|\[([^\]]*)\]\([^)]*\)", lambda m: m[1] or "", page.summary)
    html_ = (f'<section class="proj-hero"><h1>{esc(title)}</h1>'
             f'<p class="lede">{markup_inline(page.summary)}</p></section>\n'
             f'<section class="proj-section"><div class="card prose help">\n'
             + "\n".join(parts) +
             f'\n<p class="help__up" data-pagefind-ignore><a href="index.html">All help pages</a>'
             f' · {esc(group or "")}</p></div></section>')
    return title, summary, html_


def markup_inline(text: str) -> str:
    from evans.console.live import markup
    return markup.inline_html(re.sub(r"\]\(([^):]+)\)", r"](\1.html)", text))


# ──────────────────────────────────────────────────────────────
#  Simulator blocks
# ──────────────────────────────────────────────────────────────

def _default(value) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "on" if value else "off"
    if value == "":
        return "(empty)"
    return str(value)


def _ports(names) -> str:
    return ", ".join(f"<code>{esc(n)}</code>" for n in names) or "none"


_DRAWINGS = Path(__file__).resolve().parent / "assets" / "blocks"


def _drawing(name: str) -> str:
    """The block as the Model tab draws it (tools/build_block_drawings.py)."""
    path = _DRAWINGS / f"{name}.svg"
    if not path.exists():
        return ""
    return (f'<div class="ref__blk" data-pagefind-ignore>'
            f'{path.read_text(encoding="utf-8").strip()}</div>')


def blocks_page() -> tuple[str, dict]:
    from evans.sim import block_types, by_category, create
    grouped = by_category()
    count = sum(not c.hidden for c in block_types().values())
    index = "".join(
        f"<dt>{esc(cat)}</dt><dd>"
        + "".join(f'<a href="#{esc(c.type_name)}">{esc(c.type_name)}</a>' for c in blocks)
        + "</dd>"
        for cat, blocks in grouped.items())
    parts = [
        _hero("Simulator blocks", "blocks"),
        _card("Index", f'<dl class="ref-index">{index}</dl>', searched=False),
    ]
    for cat, blocks in grouped.items():
        entries = []
        for cls in blocks:
            name = cls.type_name
            try:
                inst = create(name, "b")
                ins, outs = inst.inputs, inst.outputs
            except Exception:                                   # noqa: BLE001
                ins, outs = cls.default_inputs, cls.default_outputs
            rows = "".join(
                f"<tr><td><code>{esc(p.name)}</code></td><td>{esc(p.label)}</td>"
                f'<td class="num">{esc(_default(p.default))}</td>'
                f"<td>{esc(p.kind)}"
                + (f": {', '.join(f'<code>{esc(c)}</code>' for c in p.choices)}" if p.choices else "")
                + f"</td><td>{inline(p.help) if p.help else ''}</td></tr>"
                for p in cls.params_spec)
            table = (
                '<div class="table-wrap"><table><thead><tr><th>Parameter</th>'
                "<th>Label</th><th>Default</th><th>Kind</th><th>Notes</th></tr>"
                f"</thead><tbody>{rows}</tbody></table></div>"
                if rows else "")
            entries.append(
                f'<article class="ref ref--block" data-ref="{esc(name)}">'
                f'<div class="ref__head"><div>'
                f'<h3 class="ref__sig" id="{esc(name)}">{esc(name)}'
                f'<a href="#{esc(name)}" aria-label="Link to {esc(name)}" data-pagefind-ignore>#</a></h3>'
                f'<div class="ref__body"><p>{inline(cls.description)}</p>'
                f'<p class="muted small">Inputs {_ports(ins)} · outputs {_ports(outs)}</p>'
                f"</div></div>{_drawing(name)}</div>"
                f'<div class="ref__body">{table}</div></article>')
        parts.append(_card(cat, "\n".join(entries), "cat-" + _slug(cat)))
    return "\n".join(parts), {"blocks": count}
