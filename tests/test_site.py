"""
The documentation site builds from the current code.

The reference pages are generated from the console's command groups and the
block registry, so a command or block added without what the site needs to describe it fails here rather than on the Pages build.
"""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _build_module():
    spec = importlib.util.spec_from_file_location(
        "evans_site_build", ROOT / "site" / "build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """The site built once for the file: the module, the folder, the stats."""
    build = _build_module()
    out = tmp_path_factory.mktemp("site")
    return build, out, build.build(out)


def test_site_builds_with_every_command_and_block(built):
    from evans.console import api
    from evans.sim import block_types

    build, tmp_path, stats = built

    assert stats["undocumented"] == [], "commands with no docstring"
    # The plotting commands' examples draw, and the plot ships beside the page.
    assert {"bode", "step", "margin", "rlocus"} <= set(stats["plots"])
    assert (tmp_path / "assets" / "plots" / "bode.svg").is_file()
    # Pagefind indexed the pages for the site search.
    assert (tmp_path / "pagefind" / "pagefind.js").is_file()
    for file, *_ in build.PAGES:
        assert (tmp_path / file).is_file(), file

    commands = (tmp_path / "commands.html").read_text(encoding="utf-8")
    for names in api._GROUPS.values():
        for name in names:
            assert f'id="{name}"' in commands, name
    # The examples are coloured at build time (site/highlight.py).
    assert '<span class="hl-f">' in commands and '<span class="hl-s">' in commands

    install = (tmp_path / "install.html").read_text(encoding="utf-8")
    assert "data-verify" in install and "data-verify-result" in install

    blocks = (tmp_path / "blocks.html").read_text(encoding="utf-8")
    for name, cls in block_types().items():
        if not cls.hidden:              # the compiler's own gate and hold
            assert f'id="{name}"' in blocks, name


def test_hand_written_pages_link_only_to_pages_that_exist(built):
    import re

    build, tmp_path, _ = built
    for page in tmp_path.rglob("*.html"):
        text = page.read_text(encoding="utf-8")
        for target in set(re.findall(r'\b(?:src|href)="(?!\w+:|#)([^"#?]+)', text)):
            assert (page.parent / target).is_file(), f"{page.name} links to missing {target}"


def test_every_help_page_is_on_the_site(built):
    from evans import help as pages

    build, tmp_path, _ = built
    index = (tmp_path / "help/index.html").read_text(encoding="utf-8")
    sitemap = (tmp_path / "sitemap.xml").read_text(encoding="utf-8")
    for topic in pages.topics():
        if topic == pages.HOME:
            continue
        text = (tmp_path / f"help/{topic}.html").read_text(encoding="utf-8")
        assert 'href="help:' not in text and 'href="run:' not in text, topic
        assert f"{build.URL}help/{topic}.html" in sitemap, topic
        assert f'href="{topic}.html"' in index, f"{topic} is not in the index"
    assert '<span class="hl-' in (tmp_path / "help/bode.html").read_text(encoding="utf-8")


def test_patch_notes_cover_the_current_version_and_the_issues_page_has_the_form(built):
    from evans import __version__

    build, tmp_path, _ = built
    notes = (tmp_path / "patch-notes.html").read_text(encoding="utf-8")
    assert f'id="v{__version__}"' in notes, "no patch notes for this version"
    issues = (tmp_path / "issues.html").read_text(encoding="utf-8")
    assert 'action="https://formspree.io/f/xppqgygl"' in issues
    assert 'id="bugs"' in issues and 'id="report"' in issues
    for file in ("index.html", "install.html", "patch-notes.html"):
        assert 'href="issues.html#report"' in (tmp_path / file).read_text(encoding="utf-8")


def test_every_block_has_a_drawing():
    """The Blocks page shows each block as the Model tab draws it. The
    drawings are made with Qt by tools/build_block_drawings.py and
    committed, since the site build runs without Qt: a new block, or one
    whose look changed, needs that tool run again."""
    from evans.sim import block_types

    folder = ROOT / "site" / "assets" / "blocks"
    names = {name for name, cls in block_types().items() if not cls.hidden}
    drawn = {p.stem for p in folder.glob("*.svg")}
    assert names - drawn == set(), "run python tools/build_block_drawings.py"
    assert drawn - names == set(), "drawings of blocks that no longer exist"


def test_shared_links_have_a_picture_and_the_tour_shows_the_app(built):
    build, tmp_path, _ = built
    home = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert f'property="og:image" content="{build.URL}assets/share.png"' in home
    assert (tmp_path / "assets/share.png").is_file()
    for name in build.SHOTS:
        tour = (tmp_path / ("lab.html" if name == "lab" else "tour.html")).read_text(encoding="utf-8")
        for mode in ("day", "night"):
            for shot in (name, f"phone-{name}"):        # a phone gets a part, readable
                assert (tmp_path / f"assets/shots/{shot}-{mode}.webp").is_file()
                assert f"assets/shots/{shot}-{mode}.webp" in tour


def test_a_phone_gets_one_install_screen_with_a_way_to_the_whole_page(built):
    build, tmp_path, _ = built
    install = (tmp_path / "install.html").read_text(encoding="utf-8")
    screen = install.split('class="phone-screen"')[1].split("</section>")[0]
    assert "data-send" in screen and "data-phone-more" in screen
    assert 'id="windows-col"' in install and 'classList.add("on-phone")' in install


def test_styles_and_scripts_change_address_with_their_content(built):
    import re

    build, tmp_path, _ = built
    for page in tmp_path.rglob("*.html"):
        text = page.read_text(encoding="utf-8")
        assert re.search(r'"(\.\./)?assets/site\.css\?v=[0-9a-f]{8}"', text), page.name
        assert not re.search(r'"(\.\./)?assets/[\w.-]+\.(css|js)"', text), page.name


def test_the_home_page_opens_on_the_app_moving_in_both_themes(built):
    build, tmp_path, _ = built
    home = (tmp_path / "index.html").read_text(encoding="utf-8")
    top = home.split("data-loop")[1].split("</figure>")[0]
    for mode in ("day", "night"):
        for kind in ("mp4", "webp"):
            assert (tmp_path / f"assets/video/drag-{mode}.{kind}").is_file()
            assert f"assets/video/drag-{mode}.{kind}" in top
    assert "<button" in top, "a picture that moves by itself needs a pause button"


def test_the_channels_of_the_counter_are_words_the_site_passes_on():
    import re

    worker = (ROOT / "worker/src/index.js").read_text(encoding="utf-8")
    script = (ROOT / "site/assets/download.js").read_text(encoding="utf-8")
    names = re.findall(r'"(\w+)"', re.search(r"CHANNELS = \[(.*?)\]", worker)[1])
    accepted = re.search(r"from=\((\[a-z\]\{\d+,\d+\})\)", script)[1]
    assert names and all(re.fullmatch(accepted, name) for name in names)


def test_the_build_does_not_empty_a_folder_that_is_not_a_built_site(tmp_path):
    (tmp_path / "thesis.txt").write_text("mine", encoding="utf-8")
    with pytest.raises(SystemExit):
        _build_module().build(tmp_path)
    assert (tmp_path / "thesis.txt").read_text(encoding="utf-8") == "mine"


def test_the_lab_sheet_s_answers_are_what_evans_gives(built):
    import numpy as np

    from evans.console.interpreter import Interpreter
    from evans.sim import SimModel, simulate

    lab = ROOT / "site/assets/lab"
    sheet = (built[1] / "lab.html").read_text(encoding="utf-8")
    for file in ("motor_lab.m", "motor_lab.evx", "motor_lab_answers.m"):
        assert f'href="assets/lab/{file}"' in sheet
        assert (built[1] / "assets/lab" / file).is_file()

    def say(value):
        assert str(value) in sheet, value

    # Section by section from number 1, as the sheet tells a student to.
    from evans.ui.code.sections import section_source, split_sections

    for file in ("motor_lab.m", "motor_lab_answers.m"):
        student, text = Interpreter(), (lab / file).read_text("utf-8")
        for section in split_sections(text):
            if section.title[:1].isdigit():
                for result in student.run_matlab(section_source(text, section)):
                    assert result.ok, (file, section.title, result.error)
    it = Interpreter()
    source = (lab / "motor_lab_answers.m").read_text("utf-8")
    assert all(r.ok for r in it.run_matlab(source))
    got = it.namespace
    assert np.allclose(sorted(np.ravel(got["motor_poles"])), [-90, -20])
    say(f"{got['speed_per_volt']:.1f} rad/s at 1 V")
    say(f"{got['top_speed']:.0f} rad/s at 12 V")
    say(f"{100 * (1 - got['error_P']):.0f} % of the speed")
    say(f"{got['info_PI'].Overshoot:.1f} % overshoot")
    say(f"phase margin of {got['phase_margin']:.0f}°")
    say(f"loses {got['drop_P']:.1f} rad/s")

    def run(Ki, setpoint=50.0, load=0.0, limit=False):
        model = SimModel.load(lab / "motor_lab.evx")
        model.set_params("controller", {"Ki": Ki, "limit": limit})
        model.set_params("setpoint", {"final": setpoint})
        model.set_params("load", {"final": load})
        result = simulate(model, t_end=1.0)
        return np.asarray(result.t), np.ravel(result.signal("mechanical.out"))

    say(f"{run(0.0)[1][-1]:.1f} rad/s with")
    say(f"a peak of {run(4.0)[1].max():.1f} rad/s")
    say(f"the peak is {run(4.0, 100.0)[1].max():.0f} rad/s")
    assert run(4.0, 100.0, limit=True)[1].max() < 100.1
    say(f"stays at {run(4.0, 150.0)[1][-1]:.0f} rad/s")
    say(f"stays at {run(0.0, load=0.02)[1][-1]:.1f} rad/s")
    t, speed = run(4.0, load=0.02)
    say(f"dips to {speed[t > 0.5].min():.1f} rad/s")
    assert abs(speed[-1] - 50) < 0.05
