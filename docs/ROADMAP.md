# Evans roadmap

This file now holds only what blocks 1.0.0: the tag itself and R9, the last interface
package. Everything after 1.0 is in `docs/ROADMAPv2.md`. What was built, and why, is in
`docs/HISTORY.md` (done work, part 6 for the interface packages); where the code is, in
`docs/CODEMAP.md`.

Written 2026-10-27 from four audits of the code. Cut down to open work only on
2026-11-19 (0.30.1), and to the road to 1.0 on 2026-11-29, when every other open item
moved into `docs/ROADMAPv2.md` (see the paragraph before the questions).

**How this file is kept.**
- **Only open work lives here,** as `[ ]` items. When an item is done, its text and
  notes move to the matching part of `docs/HISTORY.md` and it leaves this file.
- **Nothing open hides behind a tick.** A finished item whose note says part of it was
  not built leaves that part as its own `[ ]` item (here if it blocks 1.0, else in
  `docs/ROADMAPv2.md`).
- **Every section heading that counts items says "N open",** and the "At a glance"
  table repeats the numbers; `tests/test_roadmap_counts.py` recounts both files.
- **Decisions are marked *Decided* with a date** and are not reopened in a coding
  session. Questions waiting for Leon are in the last section.
- **At the 1.0 tag** this file is archived to the history and `docs/ROADMAPv2.md`
  becomes `docs/ROADMAP.md`.

Sizes: **S** under a day, **M** a few days, **L** a week or more.

## At a glance (2026-11-29)

| Section | Open | Next |
|---|---|---|
| 1.0 | 2 | Leon answers ROADMAPv2's questions; then the tag after R9 |
| Phase 8, interface rework (R9) | 2 | R9: the snapshots question, then the release (notes reviewed, Leon's go) |

---

## 1.0

### What blocks it

1.0 ships when these have landed: readiness, not a date (*Decided 2026-11-11*; Phase 8
added 2026-11-16). The packages are tracked where they live; only the tag is an item
here.

- **Phase 8's open package:** R9 (hardening, documentation, release). R7 (projects)
  and R8 (the Start page) are done; the Start page's look is being redone after
  Leon's review of 2026-11-29 (thin centred column, unplanned layout, unreadable
  example pictures, a window flashing up when Start opens).
- [ ] **`docs/ROADMAPv2.md`, written from scratch** (Leon, 2026-11-29): the plan after
      1.0, built from every item still open in this file, not a copy of it. Its own
      phases and order; this file's `[ ]` items each land in it or are closed in
      `docs/HISTORY.md` with a reason. At the tag, this file is archived to the history
      and `ROADMAPv2.md` becomes the roadmap. **M**
      *Drafted 2026-11-29 (`docs/ROADMAPv2.md`, 8 phases, a 100-row map from this
      file's old items). This file was trimmed to the road to 1.0 the same day.
      `docs/PROGRESSRULES.md` and `tests/test_roadmap_counts.py` already read both files.
      Waiting for Leon: its 12 questions and the one and a half proposed closures.*
- [ ] **Tag 1.0,** after which versions follow the policy below.
      *Release notes drafted 2026-11-30 in `docs/RELEASE-NOTES-1.0-draft.md` for Leon's
      review; at the tag they become the 1.0.0 section of `CHANGELOG.md` and the site's
      patch notes, and the draft file goes.*

Already landed: the MATLAB reference corpus checker (2026-11-28,
`tests/golden/test_matlab_reference.py`; it skips where `evans_reference.mat` is
absent, since that file stays out of git: *Changed 2026-11-20*, an academic
licence); the stability policy, stated in the README's and the site's
"Stability" sections, with the `.evx` round-trip test
(`tests/golden/test_model_compat.py`, frozen fixtures in `tests/fixtures/models/`);
numeric array writes in place (the trust work of 2026-11); the startup-time and size budgets; the Mac
update path. History: `docs/HISTORY.md`, part 5.

### Decided 2026-11-11 (do not reopen)

- **Windows code signing: free only.** Leon applies to the SignPath Foundation (free
  signing for OSI-licensed public projects; the publisher shown is the Foundation;
  Cedric's all-rights-reserved licence may be an obstacle). If they decline, 1.0 ships
  unsigned and the install page explains SmartScreen's "More info > Run anyway". Paid
  Certum signing only if Evans gets real users.
- **macOS notarisation: not for 1.0** (no free route; Apple's programme is $99 a year).
  The install page explains System Settings > Privacy & Security > Open Anyway. Mac
  self-update waits for notarisation; the Mac keeps offering the download page. No
  Intel build unless someone asks.
- **Linux build: not for 1.0**, maybe 2.0. 1.x runs from source on Linux.
- **`.fmdl` reading is guaranteed for all of 1.x.**
- **The Python-side API (`evans.*`) is not part of the promise;** only the
  MATLAB-compatible console, the model files and the settings are.

### The stability policy (from 1.0)

1.0 says: *you can build on Evans without it breaking under you.* It is not a claim
that Evans does everything MATLAB does (the "Not in Evans" help page says what it does
not).

**1. Model files (`.evx`, `.fmdl`).**
- Any file Evans 1.x has written opens in every later 1.x. Any `.fmdl` written
  by 0.9 or later opens in every 1.x. Reading old files never gets dropped inside
  1.x.
- The file carries a format `version` (`sim/model.py`, `VERSION`). A change that
  older readers cannot understand raises it; a newer Evans refuses a file from a
  newer format with a message, never a silent misread. Additive changes (a new
  block type, a new optional field) do not raise it.
- `.fmdl` keeps opening for good. Only `.evx` is written by default; Save As
  keeps offering `.fmdl` for as long as the format version allows it.
- The `"format"` tag stays as it is.

**2. The console's MATLAB-compatible behaviour.**
- A script that gives MATLAB's answer in 1.x keeps giving it. A change that
  alters a result is a bug fix only when the old result differed from MATLAB's;
  those go in the changelog under *Changed* with the old and new answer (0.13.0
  did this for the Unit Delay).
- New commands and new options may appear in any 1.x. A command that is in the
  help index stays, with its argument order. Where Evans differs from MATLAB on
  purpose, the help page says so, and that difference is part of the promise too.
- Not promised: the exact wording of error messages and warnings, plot
  appearance (colours, fonts, layout), Python-side internals, and anything the
  "Not in Evans" page lists. The Python console features (`evans.*`) are
  best effort until the API is documented.

**3. Saved settings.**
- Settings written by any 1.x are read by every later 1.x. A renamed or removed
  key is migrated on first start, as the settings from before 0.9 were. A setting that can no
  longer be honoured falls back to its default; it never stops Evans starting.
- Autosave recovery folders are not an archive: they are only promised to restore
  across a crash of the same version.

**4. Versioning after 1.0.** Semantic versioning, applied to the things above:
- **Patch (1.0.x):** fixes, including MATLAB-compatibility fixes, and new help.
- **Minor (1.x.0):** new commands, blocks, panes and file-format *additions*.
  Behaviour the policy promises does not change.
- **Major (2.0):** the only place a promise above may break, announced in the
  changelog's *Changed* section one minor release earlier where possible.
- Releases that are tagged but fail CI and never ship (0.12.0, 0.17.0, 0.27.0,
  0.28.0, 0.30.0) keep their changelog entry, marked as not released.

The project file (`.evproj`, Phase 8 R7) falls under rule 1 and the settings keys under
rule 3. For the project file that means: the extension, the `"format": "evans-project"`
tag and the `"loop"` key stay; `version` (now 1) is raised only by a change older
readers cannot handle, and a newer file is refused with a message, never misread;
keys a build does not know are kept when it saves; the folder layout (`models/`,
`scripts/`, `figures/`, `data/`) is only where dialogs start. What a project had open
is not in the file but in the settings, under `projects/<folder>/state`. The preference
keys in `ui/persist.py` are `startup/show` and `startup/lastProject` (the Start page),
`model/scopeOpensIn`, `appearance/reduceMotion`, `search/recent`,
`analysis/snapshotBar` and `window/integratedTitleBar`; each keeps its meaning in
1.x, and an unreadable value falls back to its default.

---

## Phase 8 — Interface rework before 1.0 ◐ **R0 to R8 done; 2 open (R9: first-use comments, the release); blocks 1.0**

Planned 2026-11-16 from a UI audit and two rounds of decisions with Leon; the audit
and the finished packages R0 to R6c, with the decisions taken while building them, are
in `docs/HISTORY.md`, part 6. What the audit found and is still open: no start screen
(R8). R7 (2026-11-28) made a project a folder that ties a model, its scripts and its
figures together on disk. The
packages are written for a coding agent that has not seen the discussion, so they spell
out behaviour, files, traps and tests. **Read 8.1 and 8.2 before any package.**

### 8.1 Decisions (Leon, 2026-11-16). Do not reopen these in a coding session.

1. **Analyse, Model and Console stay three separate workspaces** on the rail, so each
   stays uncrowded on a laptop. No merged single shell.
2. **Every workspace gets one right-hand side panel with tabs, and Cedric is always
   its last tab.** Analyse: *Loop · Design · Cedric*. Model: *Properties · Cedric*.
   Console: *Workspace · History · Cedric*.
3. **The loop editor moves from the left dock into the Analyse side panel** as the
   *Loop* tab, and is called "Loop" everywhere. "Model" means only the block-diagram
   workspace.
4. **The Apps menu is deleted.** Control System Designer and PID Tuner become the
   *Design* tab. **LTI Viewer dissolves into the panes**: a plot pane can show several
   systems. `ltiview`, `sisotool` and `pidtuner` typed at the console keep working.
5. **Fewer menus.** The menu bar becomes File · Edit · View · Help.
6. **Stability lamp and margins move to the bottom bar.** The bottom bar is
   per-workspace: Analyse shows the lamp and PM/GM/ωc, Model shows solver and file
   status (it does already), Console shows idle or running.
7. **Search (command palette) is context-sensitive by ranking, not by filtering:** the
   current workspace's actions first, then global ones, then a "Go to" section for the
   other workspaces' actions, which switch workspace when picked.
8. **Scope:** opening in its own window stays the default. Add a Dock/Undock button on
   the scope and a preference for which is the default.
9. **Projects are folders** of ordinary files (models, scripts, figures, data) with a
   small project file. Built **before 1.0**. Working without a project stays possible.
10. **Design system is untouched:** colours, shapes and fonts come from `ui/theme.py`
    and `ui/design.py` (the Holding Point system). No new colours, no rounded corners,
    no gradients.

Settled or moved: the project file's extension is `.evproj` (answered 2026-11-28). The
script editor above the command window, live Time and Frequency panes, requirement
regions on the panes and dragging poles and zeros on the panes are items 2.13, 2.10, 2.11
and 2.12 in `docs/ROADMAPv2.md`; none is in this phase.

### 8.2 Rules for every package

- **One package per session, one at a time,** in the order below unless a package
  says it can run beside another. Each ends with: the area's tests, `ruff check .`,
  then the full suite once in the background (`python -m pytest`, about 26 minutes),
  then a commit. Tick the package here and add what was found under it.
- **Model to use** is named per package (see the `model-routing` skill): *sonnet* for
  a clear spec, *opus* where structure or judgement is involved, *haiku* for searches.
- **Read first:** `docs/CODEMAP.md`, then only the files the package names.
  `ui/mainwindow.py` (1,550 lines) is searched, not read whole; the method names
  given below are grep targets.
- **Qt tests run offscreen** and fail at once on a modal dialog nobody answers
  (`tests/conftest.py`). Anything that asks the user goes through a small method the
  tests can patch, as `MainWindow._ask_theme_restart` does.
- **Persisted settings** go through `ui/persist.py` (one getter and one setter per
  key, the pattern already there). A renamed key is migrated on first start, never
  just dropped (stability policy rule 3, in the 1.0 section above). Window layout keys live
  in `MainWindow._settings()` and are cleared by *Reset layout*; preferences live in
  `persist.settings()` and are not.
- **`saveState` version.** R2 removes docks. From R2 on call
  `self.saveState(2)` and `self.restoreState(state, 2)` so a layout saved by an older
  build is ignored instead of half-applied.
- **Text and shortcuts:** sentence case, no emoji and no pictogram characters in
  labels (a test enforces it), every shortcut shown through `keys.label(...)` so a Mac
  sees ⌘. Give every new control an accessible name.
- **Colours and spacing** only from `theme.tokens()` and the constants in
  `ui/design.py` (`TIGHT`, `NORMAL`, `SECTION`, `PANEL`). Panels that compute use
  `GuardedPanel` (`ui/guard.py`) so an error shows as a banner, not a traceback.
- **Known traps** (from the UI redesign, `docs/HISTORY.md` part 3): a `str`-mixin enum comes back from
  `QComboBox.currentData()` as a plain `str`; a widget lives in one parent only;
  word-wrapped text gets taller as it gets narrower, so new side-panel content goes
  in a `QScrollArea`; a test that changes the shared window must put it back (see the
  reset fixture in `tests/golden/test_ui_layout.py`).
- **Minimum window size must not grow.** `tests/golden/test_ui_layout.py` asserts the
  budget (the window must fit 1280×720). Run it after every layout change.
- **Never hold a stale `CourseArchitecture`.** `MainWindow._new_session` shows every
  holder that must be handed the new one.
- **Tests that will need updating** as docks and menu actions go: `tests/golden/`
  `test_apps.py`, `test_apps_ui.py`, `test_cedric_ui.py`, `test_ui_layout.py`,
  `test_title_bar.py`, `test_block_shapes.py`, `test_lib_files.py`, and
  `tests/test_theme.py`. Update a test to the new behaviour; never delete one to get
  green, and say in the commit which assertions changed and why.
- **Docs travel with the code:** a changed command behaviour updates its help page
  (`src/evans/help/pages/`), and `docs/CODEMAP.md` gets a line for any new package.
  The README's counts are asserted by `tests/golden/test_packaging.py`.

### 8.3 R9, the last package

R7 (projects) and R8 (the Start page) are done, and so is R6d: `docs/HISTORY.md`, part 6.

- [ ] **R9 — Hardening, documentation, release.** *sonnet; haiku for the sweeps.* **M**
  - **Hand check on a real screen,** Windows first, Day and Night, at 1280×720 and
    at 150 % scaling. Walk this list and write what was seen under this item:
    every workspace with its side panel open on each tab; Cedric's conversation
    survives two workspace switches; drag the gain slider and the locus target
    (panes follow, one undo step); undo and redo across a preset, a snapshot and a
    console change; Ctrl+K on each workspace; quick insert all three ways; scope
    dock and undock during and after a run; create a project, quit, reopen; drop a
    `.evx`, a `.m` and a project folder on the window; every Preferences control;
    Tab reaches every control of the side panels, the palette and the Start page,
    with a visible focus frame; the glyphs from R0. Also the by-eye checks the
    finished packages left that Leon's reviews of R2 to R6 (2026-11-18 and
    2026-11-19) did not cover: the run lock on a long run of a heavy model, and a
    stiff solver, in the real window (R6d); the Docs button under the shrimp (R2); the Live
    toolbar's overflow arrow at narrow widths (R2); dragging a side panel wider,
    then closing and reopening it (R2); the Design tab at the panel's 240 px
    minimum, where the Gain page may scroll sideways (R3); the Compare menus and
    their legends in a small pane, and the shortened pane-header combos at 1280 px
    (R3); the context bar going from one line to two as the window narrows, and
    Ctrl+, and Ctrl+Shift+E from each workspace (R4); the quick-insert popup near
    the view's edges and with the mouse outside the canvas, and docking a scope
    with curves on screen, then widening the panel (R6); the vertical Properties
    tab on a short canvas (R6b); the search field beside the menus at 1280 px and
    while the window is dragged narrow, its opening animation, and a click on the
    field and on the open palette over the caption (R6c).
  - **The classic analysis tabs, by eye** (moved onto `design.SectionCard` on
    2026-11-29): System, Time, Frequency, Stability, Performance and the Design tab
    in Day and Night. Each control group is a 2 px framed card with a header rule; the
    280 px left columns (Design) still fit the spin boxes and buttons without a
    horizontal scrollbar; the hidden PID / Lead-Lag card swaps cleanly; nothing looks
    like a leftover grey group box.
  - **The Start page (R8), by eye, in the real window** (offscreen has no fonts and
    no focus ring). *Layout redesigned and checked by eye 2026-11-29* (`docs/HISTORY.md`,
    part 6: Day and Night at 1280×720, 1600×900, 1920×1080 and 860×700). Still to see by
    hand: the pictures sharp on a high-density screen (scaling 150% or more) and redrawn
    when the window is dragged wider; Tab runs numerator, denominator, Analyse, the
    preset chips, the project buttons, the recent rows, each example card and the
    header links, with a visible focus frame on the cards, chips and rows; Ctrl+0 from each
    workspace; a vanished recent project marked and removed on click; the first
    pictures appearing a moment after the page, not holding up the window; the
    *On launch* choice in a real quit and relaunch, with a project open.
  - **Contrast and colour. Done 2026-11-29** (assumptions.md, 2 and 3).
    *Measured 2026-11-23:* text passes everywhere (`ink_muted` 6.7 to 7.8:1 on both
    grounds in both themes); plot lines on the plot background (`surface`) passed
    except Day's highlight amber. *Fixed:* Day's amber `#b8900a` (2.73:1) is now
    `#a17f09` (3.46:1; one place in `ui/theme.py`, repeated in `plots.py` and the
    code editor's two). Measured with the WCAG relative-luminance formula against
    the exact plot background (Day `#f5f5f2`, Night `#17191c`): Day ink 17.03,
    amber 3.46, danger 5.67, ok 5.82, muted 7.54, reference 6.21; Night ink 14.96,
    amber 10.80, danger 7.04, ok 8.29, muted 7.20, reference 7.60; `ink_muted` on
    `ground`/`surface` 6.69/7.54 (Day) and 7.84/7.20 (Night).
    `tests/test_theme.py` asserts all of it (lines >= 3:1, muted text >= 4.5:1).
    Compare curves now differ by dash pattern as well as colour: `plots.STYLES` has
    six patterns (solid, dash, dot, dash-dot, dash-dot-dot, a long custom dash)
    against five colours, so curve 1 is solid, every later curve has its own
    pattern, and no colour/pattern pair repeats before the 30th curve. The legend
    sample draws the curve's own pen, so it matches. *Left for the hand check:*
    that the amber still reads as distinct from ink and muted grey on a real
    screen, and that the dotted and dash-dot-dot patterns read at the width the
    Compare lines have.
  - **Sweep for leftovers** (done 2026-11-23, run again 2026-11-29: nothing to change;
    the one hit left is 0.x patch notes' old "Edit-model panel", a release note
    about a past version): "Model panel",
    "Edit model", "Apply as K", "Apply to Architecture" and "Send to analysis" no
    longer appear in `src/`, `site/`, `README.md`, the help pages or docstrings.
    "LTI Viewer" is the `ltiview` app's name and "Apps" a command-index group, both
    meant; "session" means a console session or a recovery session, as intended.
    Run it once more before the release in case a package adds strings.
  - **Documentation. Done 2026-11-29 except the screenshots:** the README's interface
    text and counts (6443 tests; reduced motion in the settings line; a *Known
    limitations* section), the site's tour page (a Projects paragraph beside the Start
    page one; the shortcuts already list Ctrl+0), the issues page (*Known
    limitations*), `docs/CODEMAP.md` (Preferences' list), and R0 to R8 are in
    `docs/HISTORY.md` part 6. **Screenshots done 2026-11-29** (`python tools/capture_screenshots.py`; the theme shots are in `docs/`). Previously not done: new screenshots (`docs/theme-day.png`,
    `docs/theme-night.png`; the site copies those two) need a real screen: run
    `python tools/capture_screenshots.py` (`--out DIR` for a dry run). The site has no
    separate page on projects: they are a section of the tour.
  - **Release notes:** a section in `CHANGELOG.md` and in
    `site/pages/patch-notes.html` (`tests/test_changelog.py`). The 0.28.0 notes
    already told a returning user where the three apps went, the new menu layout,
    the moved shortcuts and Cedric on every workspace; this section adds what came
    after: projects, the Start page (Ctrl+0) and R6d.
  - **The stability policy. Done 2026-11-29:** the 1.0 section's closing line now says
    what R7 and R8 built (the `.evproj` file's `format`, `version` and unknown keys,
    the `startup/*`, `projects/*` and `appearance/reduceMotion` settings keys).
  - **Left for Leon (2026-11-29):** the hand check above on a real screen (plus the
    two by-eye items under *Contrast and colour*), the new screenshots, and the
    release itself (CHANGELOG, patch notes, the 1.0 tag). Nothing else in R9 is open.
  - **Hand check, first pass (2026-11-29):** seven bugs found on a real screen and fixed:
    the "(x1000)" on log axes, the squashed console figure strip, `help_fm` (now `help`),
    the cut-off pane combo, the duplicate Satellite preset, search matching scattered
    letters, and examples without a Scope. Details in `docs/HISTORY.md`, part 6. The
    rest of the hand check is still Leon's.
  - **150 % scaling on a real display: deferred by Leon (2026-11-29) to after 1.0**
    (`docs/ROADMAPv2.md`, 6.6).
  - **Findings from Leon's own hand check (2026-11-29):** the slider lag, Cedric's accents
    and the stuck empty folder are fixed; details in `docs/HISTORY.md`, part 6.
  - **Hand check, second pass (2026-11-29):** checked the console figure share, the axis
    label, the examples' scopes, dock and widen, project create, quit and reopen, and Start Tab
    focus: all fine except four bugs, fixed: pane combos still cut (icon width), Bode marker
    labels overlapping, scopes not opening on Run (new *Open at simulation start* Scope
    parameter, on in the examples) and a docked scope clipped by the narrow panel. Details in
    `docs/HISTORY.md`, part 6. The rest of the hand check is still Leon's.

---

- [x] **R9: the rest of the hand check.** The fourth pass (2026-11-30, a real screen at
      125 % scaling, 1280×720, Day and Night) checked: the classic analysis tabs; the Start
      page (Tab order, Ctrl+0, pictures redrawn wider, a vanished recent project, *On
      launch* across a quit and relaunch); Tab through the side panels and the palette; the
      R0 glyphs; the Live toolbar's More menu; the context bar wrapping; the vertical
      Properties tab on a short canvas; undo across a snapshot and a console change; the run
      lock on a long heavy run; the amber and the dash patterns; the leftover-strings sweep.
      Its 14 findings are fixed in 0.34.1 (`docs/HISTORY.md`, part 6). **S**
      - *Checked 2026-11-30 (fifth pass, Leon's laptop screen):* the Docs button (opens
        help); a side panel dragged wider, closed and reopened (keeps its width); the Design
        tab at the 240 px minimum (clipped, see below); quick insert at the canvas corners
        (stays inside); Ctrl+, and Ctrl+Shift+E from each workspace; the search field at the
        minimum width and its animation; the Compare menu and legend in a small pane; the
        0.34.1 fixes on screen.
      - Watch: once, in a parallel run (2026-11-30), an xdist worker crashed in
        `tests/golden/test_run_responsive.py`; it did not happen again in 18 reruns. And the
        app has the deadlock the suite had: the console builds its completion lists on a
        background thread, and a garbage collection there can free a widget while the main
        thread delivers deferred deletes. The suite now builds them up front; the app could
        do the same at start-up if it is ever seen.
      - **Releases blocked by Windows CI (2026-11-30).** 0.34.0, 0.34.1 and 0.34.2 are tagged
        but unpublished. Each Windows CI run since the per-test flush of deferred deletes
        (`tests/conftest.py`) crashed in a different Qt teardown race: a running QThread
        destroyed, garbage collection on the solver thread (both fixed on main), and last an
        access violation on a non-Python thread during `tests/test_theme.py`. None reproduces
        locally (about ten full runs). Options for Leon: keep chasing on CI, flush per module
        instead of per test, or drop the flush (the suite slows again).
      - CI, 2026-11-30: the Files tab folder test held a model index while the model
        changed; it went stale (a segfault on macOS, no rows on Linux). Fixed in the test;
        if Linux CI still fails it, look at the Files tab on Linux by hand.

- [x] **The suite in parallel** (Leon, 2026-11-30: "especially now that we're in the
      final debugging process before a major release"). Done 2026-11-30: `pytest-xdist`
      is in the `dev` extra and `python -m pytest -n 12` runs the whole suite in about
      4 minutes, against 22 minutes plain (6761 passed, 10 skipped both ways; times in
      `docs/HISTORY.md`). The plain run stays the reference before a release. *sonnet.* **S**

- [x] **R9: fifth-pass findings** (2026-11-30). **S** *Fixed in 0.35.1; the compared-curves end was the dash pattern ending on a gap (the time axis was already shared, tests added).*
      - The Design side panel at its 240 px minimum: the Gain page's *Set K for …* buttons
        and the root-locus plot are cut off at the right, with no sideways scrollbar.
      - The help window's title repeats itself: "Evans help · Evans Help".
      - Compared curves in an analysis pane end at different times (G at 5 s, T at 5.5 s);
        the Design view got one shared time axis in 0.34.1, the panes did not.
      - *Answered by Leon 2026-11-30:* Ctrl+Shift+E exports what is on screen. Done
        (File ▸ Export ▸ *Export what is shown…*).

- [ ] **R9: Leon's first-use comments on 0.35.1** (2026-11-30). **S**
      - Done: Start page: the first rail button had the focus at launch and showed its
        frame; the numerator field takes it now.
      - Done: The search palette closes on a press on the title bar or outside the window.
      - Done: The project's name in the title bar is signal yellow.
      - Done: Model toolbar on a narrow window, before *More*: the Stop and Step boxes fit
        their text, then Undo and Redo, then Linearise, lose their words. Save As is
        always in Save's small menu.
      - Done: The snapshot bar is off by default.
      - Done: Help ▸ About: no course, the stack, in development since September 2026,
        links to Walter R. Evans's Wikipedia page, the home page and Ko-fi.
      - Done: Site: much less text on the home and tour pages, the trademark footer on one
        line, the *Not in Evans* sentence gone from MATLAB scripts, the install page's
        wording.
      - Done: The home page's overview video, remade with `/brag` (2026-11-30; the plugin is
        latent-spaces/brag).
      - Open: Snapshots, now that there are projects: keep, change or drop? (Question below.)

## After 1.0

Every other open item moved on 2026-11-29 into `docs/ROADMAPv2.md`: the trust stream
(wrong answers and raw errors), the teaching and analysis workflow, other people's MATLAB
code, Simulink for daily use, plotting, platform and distribution, hardware and
identification, and the scope bets, each with its decisions, sizes and the release plan.
Its appendix maps each of the 100 items that were open here to its place there. The
bug tiers 1 and 2 of `docs/PROGRESSRULES.md` are taken from that file. v1's text before
the move is in git, in the commit before "Roadmap trimmed to the road to 1.0".

---

## Questions for Leon


- **The System tab's poles table repeats itself** (2026-11-30): *Pole* shows the complex
  value and *Re* and *Im* show it again. Dropping *Re* and *Im* would give the plot more
  room at 1280 px. Keep them, or drop them? (Not a 1.0 blocker.)

- **Snapshots, now that there are projects** (2026-11-30). A snapshot is the whole
  Analyse loop saved under a name in this session (not in a file), restorable, and
  drawable in any plot pane's *Compare* menu, so "the design before I added the lead"
  can be overlaid on the current one. Projects keep loops in files across sessions but
  hold one loop. Keep snapshots as they are (off by default), save them into the
  project's `loop.json`, or drop the bar and keep only *Compare ▸ Snapshot of this
  loop*?

None that block 1.0. (ROADMAPv2's own 12 questions are about work after 1.0; they are in
its last section.)

*Answered 2026-11-29 and moved into the items:* the corpus's open findings do not block
1.0. They ship as "Known limitations" in the README and on the site's issues page and are
fixed in 1.x. **Confirmed by Leon 2026-11-29.**
