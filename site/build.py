"""
Build the Evans documentation and download site.
================================================
::

    python site/build.py            # writes site/_build/
    python site/build.py --out DIR  # somewhere else

Plain HTML on the Holding Point design system, the same files leongorecki.eu
is built from, so the docs read as part of that site (they are served on its
subdomain, evans.leongorecki.eu). The hand-written pages are HTML fragments in ``pages/``; the
reference pages are generated from the code by :mod:`reference`, from the
checkout's ``src/`` rather than whatever copy of Evans happens to be
installed. Every link is relative, so the output works from a local folder,
``python -m http.server`` or any subpath.

Needs Evans's own dependencies (``pip install -e .``) and nothing else.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import re
import shutil
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parent
ROOT = SITE.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(SITE))

import highlight  # noqa: E402
import reference  # noqa: E402

from evans import __version__  # noqa: E402
from evans import help as help_pages  # noqa: E402

REPO = "https://github.com/leo-01000111/evans"
RELEASES = f"{REPO}/releases/latest"
KOFI = "https://ko-fi.com/leongorecki"
HOME = "https://www.leongorecki.eu/"
URL = "https://evans.leongorecki.eu/"

ARROW = ('<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><g transform="rotate({r} 12 12)" '
         'fill="none" stroke="currentColor" stroke-width="3.4" stroke-linecap="square" '
         'stroke-linejoin="miter"><path d="M3.5 12H18.5"></path><path d="M12 5.2L18.8 12L12 18.8"></path></g></svg>')

#: (file, nav label, page title, description, source). A source is a fragment
#: in pages/ or the name of a generator in reference.py.
PAGES = [
    ("index.html", "Home", "Free control-systems software: Bode, root locus, block diagrams",
     "Type a transfer function and see its step response, Bode plot and root locus. "
     "Drag a pole, draw block diagrams, run MATLAB scripts. Free, for Windows and Mac.",
     "home.html"),
    ("install.html", "Install", "Download for Windows and Mac, or run from source on Linux",
     "Download the Windows or Mac build, what to do about the first-run warning, and "
     "how to run Evans from source on Linux.",
     "install.html"),
    ("tour.html", "Tour", "A tour: plots, root locus, simulator and console",
     "What each part of Evans does, with pictures: linked plots, pole dragging, PID "
     "tuning, block diagrams, scripts and figures.", "tour.html"),
    ("commands.html", "Commands", "Control commands: tf, bode, rlocus, margin, lqr",
     "Every control command in the Evans console, with its arguments and an example, "
     "and a picture of the plot where it draws one.", "commands_page"),
    ("blocks.html", "Blocks", "Block-diagram simulator: every block",
     "Every block of the Evans simulator with its parameters: sources, transfer functions, "
     "PID, saturation, logic, scopes and more.", "blocks_page"),
    ("help/index.html", "Help", "Help: every command, with examples",
     "How to enter a plant, read the margins and tune a PID, and a page for every "
     "command in the Evans console, with its syntax and an example.", "help_index"),
    ("compatibility.html", "MATLAB scripts", "Run MATLAB .m and .mlx files in Evans",
     "What a MATLAB script or live script can use in Evans, how to run one, and what "
     "is missing.", "compatibility.html"),
    ("lab.html", "For a lab", "A control lab exercise: DC motor speed control",
     "A two-hour exercise for a first control course, with its script, block diagram and "
     "answers: tune a P and a PI controller by hand, then meet a voltage limit.",
     "lab.html"),
    ("patch-notes.html", "Patch notes", "Patch notes",
     "Every change to Evans since the first build.",
     "patch-notes.html"),
    ("issues.html", "Issues", "Known issues",
     "The bugs and gaps already known, and a form to report an issue.",
     "issues.html"),
    ("privacy.html", "Privacy", "Privacy and legal",
     "What this website and the app collect, why, and for how long.",
     "privacy.html"),
]
#: Linked from the footer only.
NOT_IN_NAV = {"privacy.html"}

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
  <meta property="og:site_name" content="Evans" />
  <meta property="og:image" content="https://evans.leongorecki.eu/assets/share.png" />
  <meta property="og:image:width" content="1200" />
  <meta property="og:image:height" content="630" />
  <meta property="og:image:alt" content="Evans: the Analyse workspace with a closed-loop step response." />
  <meta name="twitter:card" content="summary_large_image" />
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
   bar with the docs signs, Search and Download; scrolling down hides
   it. Built from the header's own signs, so the two never disagree. */
(function(){{var h=document.querySelector(".site-header"),docs=h&&h.querySelector(".docs-nav .hp-signarray");
if(!h||!docs||!("IntersectionObserver" in window))return;
var bar=null,out=false,lastY=scrollY,shown=false;
function make(){{bar=document.createElement("div");bar.className="pin-bar";
var inner=document.createElement("div");inner.className="pin-bar__inner";
var nav=document.createElement("nav");nav.setAttribute("aria-label","Documentation");
var signs=docs.cloneNode(true);nav.appendChild(signs);
var dl=h.querySelector(".header-tools [data-download]");
var sb=h.querySelector(".search-open");
inner.appendChild(nav);if(sb)inner.appendChild(sb.cloneNode(true));if(dl)inner.appendChild(dl.cloneNode(true));
bar.appendChild(inner);document.body.appendChild(bar);
var cur=signs.querySelector("[aria-current]");if(cur)signs.scrollLeft=Math.max(0,cur.offsetLeft-24);}}
function set(v){{if(v===shown)return;shown=v;if(v&&!bar)make();if(!bar)return;
bar.classList.toggle("is-in",v);bar.inert=!v;}}
new IntersectionObserver(function(e){{out=!e[0].isIntersecting;if(!out)set(false);}}).observe(h);
addEventListener("scroll",function(){{var y=scrollY,d=y-lastY;if(Math.abs(d)<6)return;lastY=y;
set(out&&d<0&&!h.classList.contains("nav-open"));}},{{passive:true}});}})();
  </script>

  <main id="main" class="wrap"{main_attrs}>
{body}
  </main>

  <footer class="site-footer" aria-label="Site footer">
    <div role="separator"><svg class="hp-marking" width="100%" height="28" aria-hidden="true" focusable="false"><defs><pattern id="hp-mk-evans" width="36" height="28" patternUnits="userSpaceOnUse"><rect class="edge" x="0.5" y="11.5" width="20" height="5" fill="currentColor" stroke-width="1"></rect></pattern></defs><rect x="0" y="0" width="100%" height="28" fill="url(#hp-mk-evans)"></rect></svg></div>
    <div class="site-footer__row">
      <p class="site-footer__copy data">Evans {version} · <a href="https://github.com/leo-01000111/evans/blob/main/LICENSE">GPL v3 licence</a>, Cedric under <a href="https://github.com/leo-01000111/evans/blob/main/LICENSE-CEDRIC">his own</a> · © Leon Górecki</p>
      <p class="site-footer__links data"><a href="{repo}">GitHub</a> · <a href="{releases}">Releases</a> · <a href="patch-notes.html">Patch notes</a> · <a href="issues.html">Known issues</a> · <a href="issues.html#report">Report an issue</a> · <a href="privacy.html">Privacy and legal</a> · <a href="{kofi}">Buy me a coffee</a> · <a href="{home}">leongorecki.eu</a></p>
    </div>
    <p class="site-footer__note">MATLAB and Simulink are registered trademarks of The MathWorks, Inc. Evans is an independent project, not affiliated with or endorsed by MathWorks.</p>
  </footer>
  <script>
(function(){{var l=location;if(l.hostname==="localhost"||l.hostname==="127.0.0.1")return;
var u="https://stats.leongorecki.eu/e",o={{p:l.pathname,r:document.referrer.split("?")[0],h:l.hostname}};if(/(?:^|; )lg_me=1/.test(document.cookie))o.m=1;var b=JSON.stringify(o);
try{{if(navigator.sendBeacon&&navigator.sendBeacon(u,new Blob([b],{{type:"text/plain"}})))return}}catch(e){{}}
try{{fetch(u,{{method:"POST",body:b,keepalive:true,mode:"cors",headers:{{"content-type":"text/plain"}}}})}}catch(e){{}}}})();
  </script>
</body>
</html>
"""


def nav(current: str) -> str:
    items = []
    for file, label, *_ in PAGES:
        if file in NOT_IN_NAV:
            continue
        if file == current:
            items.append(f'<span class="hp-sign hp-sign--location hp-sign--sm" aria-current="page"><span>{label}</span></span>')
        else:
            items.append(f'<a class="hp-sign hp-sign--direction hp-sign--sm" href="{file}"><span>{label}</span></a>')
    return "".join(items)


#: Screenshots a page can show with ``@@shot:name@@``, and what each shows.
SHOTS = {
    "theme": "Four panes over one loop: step response, Bode plot, root locus and "
             "step metrics.",
    "model": "The Model workspace: a block diagram with two PI loops around a "
             "saturating actuator, and a scope comparing their step responses with "
             "and without anti-windup.",
    "console": "The Console: stepinfo printed for a second-order system, its step "
               "response, and a 3-D surface plot beside it.",
    "design": "The Analyse workspace with the Design tab open: the closed-loop step "
              "response, and the root locus with a pole to drag.",
    "lab": "The motor's block diagram: setpoint, controller, supply, winding and shaft, "
           "with its speed in a scope beside it, short of the 50 rad/s asked for.",
}

_SHOT = re.compile(r"@@shot:(\w+)@@")


#: The same subjects on a phone, where a whole window is too small to read:
#: what each picture shows, and its height at a width of 800.
PHONE_SHOTS = {
    "theme": ("A closed-loop step response marked with its rise time, overshoot, "
              "settling time and final value.", 600),
    "model": ("Part of a block diagram, a PI controller built from two gains and an "
              "integrator, and the scope comparing the step responses with and "
              "without anti-windup.", 900),
    "console": ("The Console: stepinfo printed for a second-order system.", 680),
    "design": ("The Design tab: the gain, the damping and overshoot to aim for, the "
               "margins, and the root locus with a pole to drag.", 1280),
    "lab": ("The setpoint, controller and supply of the motor's block diagram, and the "
            "scope with its speed, short of the 50 rad/s asked for.", 900),
}


def themed_shot(name: str) -> str:
    """A screenshot in the theme the page is in, and on a phone the part of it
    that can be read there. The browser loads only the one it shows."""
    phone, height = PHONE_SHOTS[name]
    return '<figure class="shot">' + "".join(
        f'<img class="shot__{mode} shot--{where}" src="assets/shots/{file}-{mode}.webp" '
        f'width="{w}" height="{h}" loading="lazy" alt="{reference.esc(alt)}" />'
        for where, file, w, h, alt in (
            ("wide", name, 1800, 1075, SHOTS[name]),
            ("phone", f"phone-{name}", 800, height, phone))
        for mode in ("day", "night")) + "</figure>"


def smaller(picture: Path, target: Path) -> None:
    """A screenshot as lossless WebP, about half the size of its PNG."""
    from PIL import Image
    with Image.open(picture) as image:
        image.convert("RGB").save(target, "WEBP", lossless=True, method=6)


def build(out: Path) -> dict:
    if out.exists():
        # .nojekyll is written last: an earlier build has it, a folder named by
        # mistake does not.
        if any(out.iterdir()) and out != SITE / "_build" and not (out / ".nojekyll").exists():
            raise SystemExit(f"{out} holds something other than a built site; not replacing it")
        shutil.rmtree(out)
    # assets/blocks/ is inlined into blocks.html, not served.
    shutil.copytree(SITE / "assets", out / "assets", ignore=shutil.ignore_patterns("blocks"))
    shutil.copy(ROOT / "src/evans/ui/icons/app.svg", out / "assets/evans.svg")
    (out / "assets/shots").mkdir()
    for mode in ("day", "night"):
        for shot in [*SHOTS, *(f"phone-{s}" for s in PHONE_SHOTS)]:
            folder = "docs" if shot == "theme" else "docs/screenshots"
            smaller(ROOT / folder / f"{shot}-{mode}.png",
                    out / f"assets/shots/{shot}-{mode}.webp")

    generated: dict[str, tuple[str, dict]] = {}
    stats: dict = {}
    for _, _, _, _, source in PAGES:
        if not source.endswith(".html"):
            made = getattr(reference, source)()
            body, facts = made if isinstance(made, tuple) else (made, {})
            generated[source] = body, facts
            stats.update(facts)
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
    for file, label, title, description, source in PAGES:
        if source in generated:
            body = generated[source][0]
        else:
            body = (SITE / "pages" / source).read_text(encoding="utf-8")
            if "@@versions@@" in body:
                body = body.replace("@@versions@@", versions(body))
            body = _SHOT.sub(lambda m: themed_shot(m[1]), body)
            for key, value in fields.items():
                body = body.replace(f"@@{key}@@", value)
        write_page(out, file, label, title, description, body)
    for topic in help_topics():
        title, summary, body = reference.help_page(topic)
        guide = topic in help_pages.GUIDES
        write_page(out, f"help/{topic}.html", "Help",
                   title if guide else f"{title}: syntax and example", summary, body)
    (out / "404.html").write_text(not_found_page(), encoding="utf-8")
    (out / "sitemap.xml").write_text(sitemap(), encoding="utf-8")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {URL}sitemap.xml\n",
                                    encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    stamp_assets(out)
    search_index(out)
    return stats


def help_topics() -> list[str]:
    return [t for t in help_pages.topics() if t != help_pages.HOME]


def write_page(out: Path, file: str, label: str, title: str, description: str,
               body: str) -> None:
    """One page in the site's frame, its links relative to where it lies."""
    frame = TEMPLATE.format(
        title=reference.esc(title), description=reference.esc(description),
        url=URL + file.removesuffix("index.html"), home=HOME,
        back=ARROW.format(r=180), releases=RELEASES, repo=REPO, kofi=KOFI,
        version=__version__, nav=nav(file), body="@@body@@", head_extra="",
        main_attrs=f' data-pagefind-body data-pagefind-meta="section:{label}"')
    if "/" in file:
        frame = _LOCAL.sub(r'\1="../\2', frame)
    if "@@" in body:
        raise SystemExit(f"{file}: unfilled placeholder near "
                         f"{body[body.index('@@'):][:40]!r}")
    target = out / file
    target.parent.mkdir(exist_ok=True)
    target.write_text(frame.replace("@@body@@", heading_ids(coloured(body))),
                      encoding="utf-8")


#: A link of the frame to another file of the site.
_LOCAL = re.compile(r'\b(href|src)="((?!\w+:)\w[^"]*")')

_ASSET = re.compile(r'(?<=")((?:\.\./)?assets/[\w.-]+\.(?:css|js))(?=")')


def stamp_assets(out: Path) -> None:
    """Give each stylesheet and script an address that changes with its content.
    They are cached for ten minutes, so after an update a visitor could get the
    new page with the old styles."""
    def stamped(m: re.Match) -> str:
        digest = digests[m[1].removeprefix("../")]
        return f"{m[1]}?v={digest}"
    digests = {f"assets/{f.name}": hashlib.sha256(f.read_bytes()).hexdigest()[:8]
               for f in (out / "assets").iterdir() if f.is_file()}
    for page in [*out.glob("*.html"), *out.glob("help/*.html")]:
        page.write_text(_ASSET.sub(stamped, page.read_text(encoding="utf-8")),
                        encoding="utf-8")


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


_MATLAB = re.compile(r'(<pre><code class="language-matlab">)(.*?)(</code></pre>)', re.S)


def coloured(body: str) -> str:
    """Colour every MATLAB code block (``class="language-matlab"``)."""
    return _MATLAB.sub(lambda m: m[1] + highlight.matlab(html.unescape(m[2])) + m[3], body)


_SECTION_HEADING = re.compile(
    r'(<(?:section|div|article)\b[^>]*\sid="([^"]+)"[^>]*>\s*(?:<div\b[^>]*>\s*)?)<(h[1-3])>')


def heading_ids(body: str) -> str:
    """Give a section's first heading an id, ``<section id>-title``, so the
    search (Pagefind) can link to the section: it anchors its results on
    headings with an id. site.js drops the suffix when it opens a result."""
    return _SECTION_HEADING.sub(lambda m: f'{m[1]}<{m[3]} id="{m[2]}-title">', body)


def search_index(out: Path) -> None:
    """Index the built pages with Pagefind (the ``site`` extra), into
    ``out/pagefind/``. Only the <main> of each page is indexed
    (``data-pagefind-body``); the 404 page has none, so it is left out."""
    import subprocess
    try:
        import pagefind  # noqa: F401
    except ImportError:
        raise SystemExit('Pagefind is missing: pip install -e ".[site]"') from None
    subprocess.run([sys.executable, "-m", "pagefind", "--site", str(out), "--silent",
                    "--include-characters", "_"], check=True)


def sitemap() -> str:
    """Every page, for search engines; the generated reference pages most of all."""
    urls = "".join(f"  <url><loc>{URL}{file.removesuffix('index.html')}</loc></url>\n"
                   for file in [*(p[0] for p in PAGES),
                                *(f"help/{t}.html" for t in help_topics())])
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"{urls}</urlset>\n")


def not_found_page() -> str:
    """GitHub Pages serves this for any missing path, at any depth, so the page pins its relative links to the site with <base>."""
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
        repo=REPO, kofi=KOFI, version=__version__, nav=nav("404.html"), body=body, main_attrs="",
        head_extra=f'\n  <base href="{URL}" />\n  <meta name="robots" content="noindex" />')


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--out", type=Path, default=SITE / "_build")
    args = parser.parse_args(argv)
    stats = build(args.out)
    print(f"Built {len(PAGES) + len(help_topics())} pages into {args.out}: {stats['commands']} commands "
          f"({len(stats['plots'])} with a plot), "
          f"{stats['blocks']} blocks.")
    if stats["undocumented"]:
        print("Commands with no docstring: " + ", ".join(stats["undocumented"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
