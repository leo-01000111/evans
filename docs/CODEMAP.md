# Code map

A short guide to where things are, for people and coding agents new to the code.
Read this first instead of exploring: it is cheaper. Every package under `src/evans/`
is named here (`tests/test_codemap.py` checks), so a new package fails the suite until
it gets a line.

About 119,000 lines in 227 modules. The large files are listed with their size: **search
them (grep, go-to-definition), don't read them whole.**

## Packages

| Package | What it is | Start at |
|---|---|---|
| `evans` | entry point, self-test (`--check`), GitHub update check, `__version__` | `app.py`, `selftest.py` |
| `evans.core` | classical and modern control analysis, Qt-free (`Model`, Bode, Routh, LQR, PID tuning…) | `model.py`, `architecture.py`, `algebra.py` |
| `evans.console` | the MATLAB interpreter: parser/translator, runtime, and the `lib_*` command libraries | `interpreter.py`, `matlab.py` |
| `evans.console.live` | live scripts (cells), `.mlx` and live `.m` formats, LaTeX/PDF reports; Qt-free | `document.py`, `livem.py` |
| `evans.sim` | the Simulink engine: model file, compile/flatten, solver, linearise | `model.py`, `compile.py`, `solver.py` |
| `evans.sim.blocks` | the block library, one module per Simulink category | `__init__.py`, `../block.py` (the contract) |
| `evans.help` | help pages, one Markdown file per command in `help/pages/` | `__init__.py` |
| `evans.examples` | sample `.evx` models (rebuilt by `tools/build_examples.py`) | `__init__.py` |
| `evans.assistant` | Cedric's OpenRouter client and prompt protocol, Qt-free | `client.py`, `protocol.py`, `connect.py` (the browser sign-in), `keystore.py` (the system's password store) |
| `evans.ui` | the window and app-wide pieces: menus, theme, settings, updater, autosave; `side_panel.py` is each workspace's right-hand tabbed panel (`SidePanel`); `design_panel.py` is the Analyse panel's Design tab (Gain · Compensator · PID, live apply to K₂); `preferences.py` is the Preferences dialog (`preferences_dialog(window)`; theme, title bar, block boxes, snapshot bar, reduced motion, autosave, updates, startup, scope); `links.py` opens links from other people's text (web addresses only); `panes.py` the pane grid (`PaneGrid.active_index`) and each plot pane's Compare menu; `search_field.py` the one search field (centred in the title strip, `TitleBar.search_rect`; in the menu row when there is no integrated title bar), `search.py` the command palette's Qt-free matching and order (`Entry`, `score`, `rank`), `search_registry.py` what it lists (`collect(window)`), `search_popup.py` the popup, `shortcuts.py` the Help ▸ Keyboard shortcuts sheet (also the source of `help/pages/shortcuts.md`), `start_page.py` the Start workspace (`StartPage`: transfer-function entry, recent projects and files, example cards with cached pictures, presets, links; it has no side panel) | `mainwindow.py` |
| `evans.ui.console` | command window, workspace, script editor, live editor, figures | `console_dock.py` |
| `evans.ui.code` | code editing: highlighting, completion popup, hover/Ctrl+click | `editor.py`, `completion.py` |
| `evans.ui.sim` | the Model tab: canvas, palette, inspector, scope, run toolbar; `quick_insert.py` is the popup that adds a block by name (double-click, typing, a wire dropped on empty canvas); `scope_window.py` holds `ScopeView`, which is a Scope block's plot as a window (`ScopeWindow`) or a side-panel tab (`SimTab.dock_scope`) | `sim_tab.py`, `canvas.py` |
| `evans.ui.apps` | what the apps became: the plot renderer every pane uses (`LTIViewer`), the Design tab's root-locus designer and PID tuner, the snapshot bar | the widget's own module |
| `evans.ui.tabs` | the classical analysis tabs (System, Time, Frequency, Stability…) | the tab's own module |
| `evans.ui.tabs.modern` | the state-space views (Modern tab) | `modern_tab.py`, `context.py` |
| `evans.ui.diagram` | the fixed 2-DOF loop's diagram | `fixed_diagram.py` |
| `evans.ui.assistant` | Cedric's panel (the last side-panel tab of every workspace), what he reads (`sources.py`) and the Ask Cedric buttons | `panel.py` |

## Tools (`tools/`)

`compare_octave.py` runs the lines of `octave_cases.m` and the help pages' examples in GNU Octave and in Evans and lists the differences; `octave_known.txt` holds the settled ones. `--record` writes the answers the two agree on to `tests/fixtures/octave_answers.json`, which `tests/golden/test_octave_answers.py` checks in every run.

`test_installer.ps1` installs the last release, updates it with the new installer and uninstalls it; CI runs it on a tag, and it refuses to run elsewhere.

| Script | What it does |
|---|---|
| `build_notices.py` | writes the third-party licence notices `packaging/evans.spec` puts in every build (texts the wheels lack are in `packaging/licences/`) |
| `qt_keyboard.py` | keeps Qt Virtual Keyboard (GPL only) out of a build, and stops a build that has it; run by `packaging/evans.spec` |
| `build_examples.py` | rebuilds the `.evx` examples under File > Examples |
| `build_lab_fixtures.py` | rebuilds the live scripts in `tests/fixtures/labs` |
| `probe_edges.py` | calls every console function with awkward inputs (see below) |
| `capture_screenshots.py` | regenerates the screenshots from real windows, Day and Night, on throwaway INI settings (the user's settings stay as they are): `docs/theme-day.png` and `docs/theme-night.png` (README and the site) plus Start, Model and Console under `docs/screenshots/`. `python tools/capture_screenshots.py [--out DIR] [--only NAME ...]`; run it at every release; tested by `tests/test_capture_tool.py` |

## Large files: search, don't read

| File | Lines | Holds |
|---|---|---|
| `console/matlab_runtime.py` | 12500 | everything translated MATLAB calls: indexing, assignment, cells, structs, errors, `InputParser` |
| `console/matlab.py` | 2800 | the MATLAB → Python translator (parser, `classdef`, nested functions) |
| `console/lib_*.py` | 500–2100 each | commands, grouped: `lib_plot`, `lib_optim`, `lib_files`, `lib_stats`, `lib_signal`, `lib_dates`, `lib_tables`, `lib_sparse`, `lib_system`, `lib_text`, `lib_cells`, `lib_lang`, `lib_sim`, `lib_types`, `lib_ui`, `lib_classes`, `lib_args` (`arguments` blocks), `lib_handles` (what `h = plot(...)` returns), `lib_maths`, `lib_strings`, `lib_common`, `lib_categorical`, `lib_plot_more`, `lib_compat` (what shared course scripts expect), `lib_control` (partial fractions, test signals, singular values, `connect`; the wiring itself is `core/interconnect.py`); beside them `matobjects` (tables, strings and dates in `.mat` files), `time_axis` (dates and durations on a plot) and `retime` |
| `console/chars.py` | 130 | library functions on char arrays of several rows |
| `console/tex_text.py` | 300 | the TeX of plot labels, to HTML and mathtext |
| `console/figure_mpl.py` | 1200 | matplotlib rendering (3-D, pies, PDF/EPS) |
| `ui/console/figure_view.py` | 1700 | pyqtgraph rendering of 2-D figures, data tips |
| `ui/mainwindow.py` | 2900 | the window: menus, side panels, layout, quit, recovery |
| `ui/plots.py` | 1500 | plot widgets shared by the analysis tabs |
| `ui/sim/sim_tab.py` | 2200 | the Model workspace: toolbar, runs, files, scopes, inspector |
| `ui/sim/canvas.py` | 1500 | the diagram: placing, wiring, moving, selecting, undo |
| `console/api.py` | 1700 | the control commands as Python functions, shared by both console languages |
| `sim/solver.py` | 1600 | the simulation engine (steps, zero crossings, sample hits) |

## Where to look for…

- **A console command** (`foo(...)`): `grep -n "def foo\b" src/evans/console/lib_*.py`;
  its help page is `src/evans/help/pages/foo.md`; its tests `tests/golden/test_lib_<group>.py`.
  `python tools/probe_edges.py foo` calls it with awkward inputs and lists the raw
  Python errors that reach the user. A run over every function (about 10 s) is part of the
  suite (`tests/golden/test_edge_probe.py`), so a new function that leaks one fails it.
- **A MATLAB language feature** (indexing, `end`, cells, errors): `matlab.py` translates it,
  `matlab_runtime.py` runs it; tests in `tests/golden/test_matlab*.py` and
  `test_confident_liars.py`.
- **A Simulink block**: `sim/blocks/<category>.py`; the contract is `sim/block.py`; how
  the canvas draws it is `ui/sim/items.py`.
- **A menu action**: `ui/mainwindow.py` `_build_menus` (File · Edit · View · Help; the
  settings are in `ui/preferences.py`, the presets in `_build_plant_menu`, the stability
  lamp and margins in `LoopStatus`, `ui/context_bar.py`, shown in the status bar).
- **Something saved between sessions**: `ui/persist.py` (QSettings keys); window layout,
  side panels included (`side/<workspace>/open|tab|width`), in `MainWindow.save_layout`.
- **Files from someone else**: opening one runs nothing in it. `sim/workspace.py`
  `has_code` / `is_plain`, the question in `SimTab.code_allowed`, the canvas's
  `may_compile`, the live editor's `_own`; tests `tests/golden/test_untrusted_files.py`.
- **Writing a user's file**: `evans/files.py` (whole or not at all). Halves away from zero: `evans/numerics.py`. Errors nothing caught
  are shown and logged by `ui/crashlog.py`, which also logs what the panels catch and one
  line of system details per start; tests `tests/golden/test_safe_start_and_save.py`. Help ▸
  Report a problem is `ui/report_dialog.py`; tests `tests/golden/test_report.py`.
- **Projects** (a folder with one `<name>.evproj` and ordinary files): the Qt-free core is
  `evans/project.py` (`create`, `load`, `save`, `find`, `files`, the loop's `loop.json`);
  tests `tests/test_project.py`, the frozen fixture `tests/fixtures/projects/v1/`. The
  window's side: `MainWindow.open_project` / `close_project` / `save_project_loop`, the
  Console's Files tab and where file dialogs start in `ui/project_files.py`, what a
  project had open in `persist.project_state`; tests `tests/golden/test_project_ui.py`.
- **The Start page** (Ctrl+0, the first `Workspace`, shown at launch by `MainWindow.apply_startup`, which `app.py` calls after `restore_layout`): `ui/start_page.py`; it hands over to `MainWindow.begin_with`, `apply_preset`, `open_example`, `open_recent`, `new_project`; its example pictures come from `ui/sim/export.py` `model_pixmap` (blocks and wires only, a scene with no view; `ui/sim/items.py` `add_diagram`); Preferences ▸ On launch is `persist.startup_show`. Tests: `tests/golden/test_start_ui.py`.
- **A workspace's side panel** (Loop, Properties, Workspace, Cedric…): `ui/side_panel.py`;
  the main window builds them and moves Cedric between them (`_place_cedric`).
- **Design and compare** (`sisotool`, `pidtuner`, `ltiview`): `ui/design_panel.py` writes K₂
  through `MainWindow.change_loop`; `MainWindow.open_app` routes the console commands;
  tests in `tests/golden/test_apps_ui.py`.
- **PID tuning**: sliders in `core/pidtune.py` (closed form); *limits tuning* (overshoot, settling,
  DC error, margins → optimiser) in `core/pidlimits.py`, its panel in `ui/apps/pid_tuner.py`
  (`_build_limits`); tests `tests/test_pidlimits.py`, `tests/golden/test_apps_ui.py -k limits`.
- **The command palette** (Ctrl+K, Ctrl+Shift+P, and the search field in the title strip: `ui/search_field.py`, `MainWindow.search_field`; the popup grows out of the field): the window's
  `show_search`; ranking in `ui/search.py` (tests: `tests/test_search.py`, Qt-free), the entry
  list in `ui/search_registry.py`, the popup in `ui/search_popup.py`; a menu action reaches
  it by itself, a workspace-specific one needs `action.setProperty("workspace", ...)` in
  `_build_menus`. Tests: `tests/golden/test_search_ui.py`.
- **Theme colours and spacing**: `ui/theme.py`, `ui/design.py`.
- **Garbage collection**: automatic collection is off; `ui/collector.py` collects from the
  event loop (the app) or between tests (`tests/conftest.py`), because a collection that
  starts mid-Qt-call can delete a widget Python owns while Qt still uses it (heap corruption
  on Windows). Tests: `tests/test_collector.py`.

## Tests by area

Run only the area you changed while working; run the full suite (about 26 minutes) once
before committing. The full suite runs in parallel with `python -m pytest -n 12`
(pytest-xdist; about 4 to 5 minutes instead of 22; each worker has its own temp folder, so
the scratch settings in `tests/conftest.py` are per worker; do not run two full suites at
once). `tests/test_startup_budget.py` skips its time check under `-n`; the plain run still
enforces it.

| Area changed | Run |
|---|---|
| a console command / `lib_*` | `python -m pytest tests/golden/test_lib_<group>.py -q` |
| the MATLAB language | `python -m pytest tests/golden -q -k "matlab or liars or lang or classdef or nd_arrays or types"` |
| `sim` or a block | `python -m pytest tests/golden -q -k "sim or canvas or scope"` |
| `core` analysis | the module's own `tests/test_<module>.py` (Qt-free, fast), then `tests/golden/test_analysis_values.py` |
| live scripts | `python -m pytest tests -q -k "live or mlx or lab_scripts"` |
| a window or widget | the matching `tests/golden/test_*_ui.py` |
| the command palette or the shortcut sheet | `python -m pytest tests/test_search.py tests/golden/test_search_ui.py -q` |
| help pages | `python -m pytest tests/test_help.py -q` |
| README numbers (counts) | `python -m pytest tests/golden/test_packaging.py -q` |

`ruff check .` always. Qt tests run offscreen; a modal dialog no test answers fails at
once (`tests/conftest.py`).

## The site (`site/`)

The documentation and download site, served at
[evans.leongorecki.eu](https://evans.leongorecki.eu/): plain HTML on the
Holding Point design system, the same CSS and fonts as leongorecki.eu. Build it from the
repository root with Evans's dependencies installed: `python site/build.py` writes
`site/_build/` (ignored); open `site/_build/index.html`, or serve it with
`python -m http.server -d site/_build`.

| Path | What it is |
|---|---|
| `site/build.py` | the page template, the navigation and the build |
| `site/reference.py` | the generated pages: console commands, simulator blocks |
| `site/pages/` | the hand-written pages (home, install, tour, MATLAB compatibility, patch notes) as HTML fragments |
| `site/assets/` | `site.css`, plus `tokens.css`, `components.css`, `theme.js` and the fonts copied from the website's repository |

The command and block pages are read out of the code (`api._GROUPS` and the commands'
docstrings, the block registry and each block's `params_spec`), so they cannot drift;
`tests/test_site.py` builds the site and checks every command and block is on it. In the
hand-written pages `@@version@@`, `@@n_commands@@`, `@@n_blocks@@`, `@@releases@@` and
`@@repo@@` are filled in from the code. The patch notes are written by hand: add a
section with `id="v<version>"` when the version changes, or `tests/test_site.py` fails.
The issue form posts to Formspree (`assets/issue-form.js` sends it in the background and
shows the answer under the button; without JavaScript it is a plain form post).
`.github/workflows/pages.yml` builds the site on every push and pull request and deploys
it from `main` (the repository's Pages source must be **GitHub Actions**).
