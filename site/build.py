"""
Build the Evans documentation and download site.
================================================
::

    python site/build.py            # writes site/_build/
    python site/build.py --out DIR  # somewhere else

Plain HTML on the Holding Point design system, the same files leongorecki.eu
is built from, so the docs read as part of that site (they are served from
it, at /evans/). The hand-written pages are HTML fragments in ``pages/``; the
reference pages are generated from the code by :mod:`reference`, from the
checkout's ``src/`` rather than whatever copy of Evans happens to be
installed. Every link is relative, so the output works from a local folder,
``python -m http.server`` or any subpath.

Needs Evans's own dependencies (``pip install -e .``) and nothing else.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from html.parser import HTMLParser
from pathlib import Path

SITE = Path(__file__).resolve().parent
ROOT = SITE.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(SITE))

import reference  # noqa: E402

from evans import __version__  # noqa: E402

REPO = "https://github.com/leo-01000111/evans"
RELEASES = f"{REPO}/releases/latest"
KOFI = "https://ko-fi.com/leongorecki"
HOME = "https://www.leongorecki.eu/"
URL = "https://www.leongorecki.eu/evans/"

ARROW = ('<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><g transform="rotate({r} 12 12)" '
         'fill="none" stroke="currentColor" stroke-width="3.4" stroke-linecap="square" '
         'stroke-linejoin="miter"><path d="M3.5 12H18.5"></path><path d="M12 5.2L18.8 12L12 18.8"></path></g></svg>')

#: (file, nav label, page title, description, source). A source is a fragment
#: in pages/ or the name of a generator in reference.py.
PAGES = [
    ("index.html", "Home", "A control-systems workbench",
     "Classical and modern control, a block-diagram simulator and a MATLAB-shaped "
     "command window in one desktop app. Free for Windows and Apple Silicon Macs, "
     "or run it from source.",
     "home.html"),
    ("install.html", "Install", "Install Evans",
     "Download the Windows or Mac build, get past SmartScreen or Gatekeeper, or run "
     "Evans from source.",
     "install.html"),
    ("tour.html", "Tour", "A tour of Evans",
     "The workspaces, the pane grid, the console, scripts, figures, the simulator, "
     "the design apps and snapshots.", "tour.html"),
    ("commands.html", "Commands", "Console commands",
     "Every console command, generated from the code.", "commands_page"),
    ("blocks.html", "Blocks", "Simulator blocks",
     "Every simulator block and its parameters, generated from the code.", "blocks_page"),
    ("compatibility.html", "MATLAB scripts", "MATLAB compatibility",
     "What a MATLAB script or live script can use in Evans.", "compatibility.html"),
    ("patch-notes.html", "Patch notes", "Patch notes",
     "Every change to Evans since the first build.",
     "patch-notes.html"),
    ("issues.html", "Issues", "Known issues",
     "The bugs and gaps already known, and a form to report an issue.",
     "issues.html"),
]

TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />{head_extra}
  <title>{title} · Evans</title>
  <meta name="description" content="{description}" />
  <meta name="theme-color" content="#e7e8e3" media="(prefers-color-scheme: light)" />
  <meta name="theme-color" content="#0e0f11" media="(prefers-color-scheme: dark)" />
  <meta property="og:type" content="website" />
  <meta property="og:title" content="{title} · Evans" />
  <meta property="og:description" content="{description}" />
  <meta property="og:url" content="{url}" />
  <link rel="canonical" href="{url}" />
  <link rel="icon" href="assets/evans.svg" type="image/svg+xml" />
  <link rel="preload" href="assets/fonts/archivo-latin-wdth-normal.woff2" as="font" type="font/woff2" crossorigin />
  <script src="assets/theme.js"></script>
  <script src="assets/download.js" defer></script>
  <script src="assets/site.js" defer></script>
  <link rel="stylesheet" href="assets/tokens.css" />
  <link rel="stylesheet" href="assets/components.css" />
  <link rel="stylesheet" href="assets/site.css" />
</head>
<body>
<a class="skip-link" href="#main">Skip to main content</a>
  <header class="site-header">
    <div class="header-inner">
      <nav class="hp-signarray" aria-label="Site">
        <a class="hp-sign hp-sign--direction hp-sign--sm home-sign" href="{home}" aria-label="Leon Górecki"><svg class="lg-mark" viewBox="0 0 64 64" aria-hidden="true" focusable="false"><rect width="64" height="64" rx="2" fill="#121314"/><rect x="5.5" y="5.5" width="53" height="53" fill="none" stroke="#f5c518" stroke-width="3"/><g fill="#f5c518"><rect x="13" y="16" width="7" height="32"/><rect x="13" y="41" width="17" height="7"/><rect x="33" y="16" width="18" height="7"/><rect x="33" y="16" width="7" height="32"/><rect x="33" y="41" width="18" height="7"/><rect x="44" y="30" width="7" height="18"/><rect x="41" y="30" width="10" height="5"/></g></svg>{back}<span>Leon Górecki</span></a>
        <span class="hp-sign hp-sign--location hp-sign--sm"><span>Evans</span></span>
      </nav>
      <div class="header-tools">
        <button type="button" class="hp-btn hp-btn--ghost hp-btn--sm search-open" aria-label="Search the site" title="Search the site (/)" hidden><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><g fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="square"><circle cx="10.5" cy="10.5" r="6"></circle><path d="M15 15l5.5 5.5"></path></g></svg><span>Search</span><kbd>/</kbd></button>
        <div class="hp-lang" role="group" aria-label="Theme" data-theme-toggle hidden><button type="button" data-set-theme="light" aria-pressed="false">Day</button><button type="button" data-set-theme="dark" aria-pressed="false">Night</button></div>
        <div class="header-actions">
        <a class="hp-btn hp-btn--ghost hp-btn--sm hp-btn--issue" href="issues.html#report" aria-label="Report an issue" title="Report an issue"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><g fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="square" stroke-linejoin="miter"><path d="M8 9h8v6a4 4 0 0 1-8 0z"></path><path d="M9.5 9V7.5a2.5 2.5 0 0 1 5 0V9"></path><path d="M12 11v7"></path><path d="M8 12H4"></path><path d="M20 12h-4"></path><path d="M8.5 16.5L5 19"></path><path d="M15.5 16.5L19 19"></path><path d="M8.5 9.5L5 7"></path><path d="M15.5 9.5L19 7"></path></g></svg><span>Report an issue</span></a>
        <a class="hp-btn hp-btn--secondary hp-btn--sm" href="install.html" data-download data-download-short><span>Download</span></a>
        </div>
        <button type="button" class="hp-btn hp-btn--ghost hp-btn--sm nav-toggle" aria-controls="docs-nav" aria-expanded="false" hidden><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><g fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="square"><path d="M4 6h16"></path><path d="M4 12h16"></path><path d="M4 18h16"></path></g></svg><span>Menu</span></button>
      </div>
    </div>
    <nav class="docs-nav" id="docs-nav" aria-label="Documentation"><div class="hp-signarray">{nav}</div></nav>
  </header>
  <script>
(function(){{var h=document.querySelector(".site-header"),b=h&&h.querySelector(".nav-toggle");if(!b)return;
h.classList.add("js-nav");b.hidden=false;
var mq=matchMedia("(max-width: 640px)"),tg=h.querySelector("[data-theme-toggle]"),tools=h.querySelector(".header-tools"),dn=h.querySelector(".docs-nav");
function place(){{if(!tg)return;if(mq.matches)dn.appendChild(tg);else tools.insertBefore(tg,tools.firstChild)}}place();if(mq.addEventListener)mq.addEventListener("change",place);
b.addEventListener("click",function(){{var o=h.classList.toggle("nav-open");b.setAttribute("aria-expanded",o?"true":"false")}});
document.addEventListener("keydown",function(e){{if(e.key==="Escape"&&h.classList.contains("nav-open")){{h.classList.remove("nav-open");b.setAttribute("aria-expanded","false");b.focus()}}}});}})();
/* Pinned bar: once the header is out of view, scrolling up brings back a slim
   bar with the Evans sign, the docs signs and Download; scrolling down hides
   it. Built from the header's own signs, so the two never disagree. */
(function(){{var h=document.querySelector(".site-header"),docs=h&&h.querySelector(".docs-nav .hp-signarray");
if(!h||!docs||!("IntersectionObserver" in window))return;
var bar=null,out=false,lastY=scrollY,shown=false;
function make(){{bar=document.createElement("div");bar.className="pin-bar";
var inner=document.createElement("div");inner.className="pin-bar__inner";
var nav=document.createElement("nav");nav.setAttribute("aria-label","Documentation");
var signs=docs.cloneNode(true);nav.appendChild(signs);
var dl=h.querySelector(".header-tools [data-download]");
inner.appendChild(nav);if(dl)inner.appendChild(dl.cloneNode(true));
bar.appendChild(inner);document.body.appendChild(bar);
var cur=signs.querySelector("[aria-current]");if(cur)signs.scrollLeft=Math.max(0,cur.offsetLeft-24);}}
function set(v){{if(v===shown)return;shown=v;if(v&&!bar)make();if(!bar)return;
bar.classList.toggle("is-in",v);bar.inert=!v;}}
new IntersectionObserver(function(e){{out=!e[0].isIntersecting;if(!out)set(false);}}).observe(h);
addEventListener("scroll",function(){{var y=scrollY,d=y-lastY;if(Math.abs(d)<6)return;lastY=y;
set(out&&d<0&&!h.classList.contains("nav-open"));}},{{passive:true}});}})();
  </script>

  <main id="main" class="wrap">
{body}
  </main>

  <footer class="site-footer" aria-label="Site footer">
    <div role="separator"><svg class="hp-marking" width="100%" height="28" aria-hidden="true" focusable="false"><defs><pattern id="hp-mk-evans" width="36" height="28" patternUnits="userSpaceOnUse"><rect class="edge" x="0.5" y="11.5" width="20" height="5" fill="currentColor" stroke-width="1"></rect></pattern></defs><rect x="0" y="0" width="100%" height="28" fill="url(#hp-mk-evans)"></rect></svg></div>
    <div class="site-footer__row">
      <p class="site-footer__copy data">Evans {version} · GPL v3 licence · © Leon Górecki</p>
      <p class="site-footer__links data"><a href="{repo}">GitHub</a> · <a href="{releases}">Releases</a> · <a href="patch-notes.html">Patch notes</a> · <a href="issues.html">Known issues</a> · <a href="issues.html#report">Report an issue</a> · <a href="{kofi}">Buy me a coffee</a> · <a href="{home}">leongorecki.eu</a></p>
    </div>
    <p class="site-footer__note">MATLAB and Simulink are registered trademarks of The MathWorks, Inc. Evans is an independent project, not affiliated with or endorsed by MathWorks.</p>
  </footer>
  <script>
(function(){{var l=location;if(l.hostname==="localhost"||l.hostname==="127.0.0.1")return;
var u="https://stats.leongorecki.eu/e",o={{p:l.pathname,r:document.referrer,h:l.hostname}};if(/(?:^|; )lg_me=1/.test(document.cookie))o.m=1;var b=JSON.stringify(o);
try{{if(navigator.sendBeacon&&navigator.sendBeacon(u,new Blob([b],{{type:"text/plain"}})))return}}catch(e){{}}
try{{fetch(u,{{method:"POST",body:b,keepalive:true,mode:"cors",headers:{{"content-type":"text/plain"}}}})}}catch(e){{}}}})();
  </script>
</body>
</html>
"""


def nav(current: str) -> str:
    items = []
    for file, label, *_ in PAGES:
        if file == current:
            items.append(f'<span class="hp-sign hp-sign--location hp-sign--sm" aria-current="page"><span>{label}</span></span>')
        else:
            items.append(f'<a class="hp-sign hp-sign--direction hp-sign--sm" href="{file}"><span>{label}</span></a>')
    return "".join(items)


def build(out: Path) -> dict:
    if out.exists():
        shutil.rmtree(out)
    # assets/blocks/ is inlined into blocks.html, not served.
    shutil.copytree(SITE / "assets", out / "assets", ignore=shutil.ignore_patterns("blocks"))
    shutil.copy(ROOT / "src/evans/ui/icons/app.svg", out / "assets/evans.svg")
    (out / "assets/shots").mkdir()
    for shot in ("theme-day.png", "theme-night.png"):
        shutil.copy(ROOT / "docs" / shot, out / "assets/shots" / shot)

    generated: dict[str, tuple[str, dict]] = {}
    stats: dict = {}
    for _, _, _, _, source in PAGES:
        if not source.endswith(".html"):
            generated[source] = getattr(reference, source)()
            stats.update(generated[source][1])
    (out / "assets/plots").mkdir()
    for name, svg in stats.get("plots", {}).items():
        (out / "assets/plots" / f"{name}.svg").write_text(svg, encoding="utf-8")

    from evans.sim import block_types
    fields = {
        "version": __version__,
        "n_commands": str(stats["commands"]),
        "n_blocks": str(sum(not c.hidden for c in block_types().values())),
        "releases": RELEASES,
        "repo": REPO,
        "kofi": KOFI,
    }
    index: list[dict] = []
    for file, label, title, description, source in PAGES:
        if source in generated:
            body = generated[source][0]
        else:
            body = (SITE / "pages" / source).read_text(encoding="utf-8")
            if "@@versions@@" in body:
                body = body.replace("@@versions@@", versions(body))
            for key, value in fields.items():
                body = body.replace(f"@@{key}@@", value)
        page = TEMPLATE.format(
            title=reference.esc(title), description=reference.esc(description),
            url=URL + ("" if file == "index.html" else file), home=HOME,
            back=ARROW.format(r=180), releases=RELEASES, repo=REPO, kofi=KOFI,
            version=__version__, nav=nav(file), body=body, head_extra="")
        if "@@" in page:
            raise SystemExit(f"{file}: unfilled placeholder near "
                             f"{page[page.index('@@'):][:40]!r}")
        (out / file).write_text(page, encoding="utf-8")
        index += search_entries(file, label, title, body)
    (out / "search.json").write_text(
        json.dumps(index, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (out / "404.html").write_text(not_found_page(), encoding="utf-8")
    (out / "sitemap.xml").write_text(sitemap(), encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    return stats


_RELEASE = re.compile(r'<section class="proj-section" id="v(\d+)\.(\d+)\.(\d+)">')


def versions(notes: str) -> str:
    """The patch notes' list of releases, read from the release sections
    themselves: one entry per minor version, its patches beside it."""
    minors: dict[str, list[tuple[str, str]]] = {}
    for major, minor, patch in _RELEASE.findall(notes):
        minors.setdefault(f"{major}.{minor}", []).append((patch, f"v{major}.{minor}.{patch}"))
    out = []
    for name, patches in minors.items():
        patches.sort(key=lambda p: int(p[0]))
        head = f'<a href="#{patches[0][1]}">{name}</a>'
        rest = "".join(f'<a class="versions__patch" href="#{ident}">.{patch}</a>'
                       for patch, ident in patches[1:])
        out.append(f'<span class="versions__minor">{head}{rest}</span>')
    return "".join(out)


class _Sections(HTMLParser):
    """Every element with an id in a page body: its title (the first heading
    inside it, or a command's or block's name line) and its text."""

    VOID = {"br", "img", "input", "meta", "link", "hr", "source", "wbr"}
    HIDDEN = {"script", "style", "svg", "select", "form"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.open: list[dict] = []
        self.found: list[dict] = []

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            return
        a = dict(attrs)
        entry = {"tag": tag, "id": a.get("id"), "title": None, "text": [], "for": None}
        heading = tag in ("h1", "h2", "h3") or "ref__sig" in (a.get("class") or "")
        self.open.append(entry)
        if heading:
            for owner in reversed(self.open):
                if owner["id"] and owner["title"] is None:
                    owner["title"] = []
                    entry["for"] = owner
                    break

    def handle_endtag(self, tag):
        while self.open:
            entry = self.open.pop()
            if entry["id"] and entry["title"]:
                self.found.append(entry)
            if entry["tag"] == tag:
                break

    def handle_data(self, data):
        text = " ".join(data.split())
        if not text or any(e["tag"] in self.HIDDEN for e in self.open):
            return
        for entry in self.open:
            if entry["for"] is not None:
                entry["for"]["title"].append(text)
            elif entry["id"]:
                entry["text"].append(text)


def search_entries(file: str, label: str, title: str, body: str) -> list[dict]:
    """The site search's entries for one page: the page, and every part of
    it with an id and a heading (a command, a block, a release, a section).
    Short texts only: the search matches titles first and text after."""
    parser = _Sections()
    parser.feed(body)
    entries = [{"t": title, "p": label, "u": file, "x": ""}]
    for e in parser.found:
        raw = " ".join(e["title"])
        heading = raw.rstrip("#").strip()
        text = " ".join(e["text"])
        text = text[len(raw):].strip() if text.startswith(raw) else text
        entries.append({"t": heading, "p": label, "u": f"{file}#{e['id']}", "x": text[:600]})
    return entries


def sitemap() -> str:
    """Every page, for search engines; the generated reference pages most of all."""
    urls = "".join(f"  <url><loc>{URL}{'' if file == 'index.html' else file}</loc></url>\n"
                   for file, *_ in PAGES)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"{urls}</urlset>\n")


def not_found_page() -> str:
    """GitHub Pages serves this for any missing path under /evans/, at any
    depth, so the page pins its relative links to the site with <base>."""
    body = f"""    <section class="proj-hero">
      <h1>No page here</h1>
      <p class="lede">The address may be mistyped, or the page may have moved.</p>
      <div class="cta">
        <a class="hp-btn hp-btn--primary" href="index.html"><span>Evans home</span>{ARROW.format(r=0)}</a>
        <a class="hp-btn hp-btn--ghost" href="install.html"><span>Install</span></a>
        <a class="hp-btn hp-btn--ghost" href="commands.html"><span>Commands</span></a>
      </div>
    </section>"""
    return TEMPLATE.format(
        title="Page not found", description="This page does not exist on the Evans site.",
        url=URL + "404.html", home=HOME, back=ARROW.format(r=180), releases=RELEASES,
        repo=REPO, kofi=KOFI, version=__version__, nav=nav("404.html"), body=body,
        head_extra=f'\n  <base href="{URL}" />\n  <meta name="robots" content="noindex" />')


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--out", type=Path, default=SITE / "_build")
    args = parser.parse_args(argv)
    stats = build(args.out)
    print(f"Built {len(PAGES)} pages into {args.out}: {stats['commands']} commands "
          f"({len(stats['plots'])} with a plot), "
          f"{stats['blocks']} blocks.")
    if stats["undocumented"]:
        print("Commands with no docstring: " + ", ".join(stats["undocumented"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
