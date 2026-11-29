# Evans roadmap

What is still open, the decisions that stand, and the order of work. What was built,
and why, is in `docs/HISTORY.md`; where the code is, in `docs/CODEMAP.md`.

Written 2026-10-27 from four audits of the code (MATLAB language, Simulink, toolboxes,
workflow/interop). Cut down to open work only on 2026-11-19 (0.30.1); everything
finished before then, with its notes, moved to `docs/HISTORY.md`, part 4 and part 6.

**How this file is kept.**
- **Only open work lives here,** as `[ ]` items. When an item is done, its text and
  notes move to the matching part of `docs/HISTORY.md` and it leaves this file.
- **Nothing open hides behind a tick.** A finished item whose note says part of it was
  not built leaves that part here as its own `[ ]` item.
- **Every phase heading counts its `[ ]` items.** ◐ means the phase's planned core is
  done and items are left; ○ means the phase has not started. A phase with no items
  left moves to the history whole (Phase 4 still has the gaps its done items left).
- **Decisions are marked *Decided* with a date** and are not reopened in a coding
  session. Questions waiting for Leon are in the last section.

Sizes: **S** under a day, **M** a few days, **L** a week or more.

## At a glance (2026-11-29)

| Section | Open | Next |
|---|---|---|
| 1.0 | 2 | ROADMAPv2, then the tag after Phase 8's R9 |
| Phase 1, data work at the console | 6 | |
| Phase 2, Simulink for daily use | 28 | Cedric inside subsystems; the speed benchmark, then the quick speed wins |
| Phase 3, plotting | 6 | TeX text in labels (after the hold) |
| Phase 4, other people's MATLAB code | 13 | |
| Phase 5, hardware, identification, symbolic | 4 | not started |
| Phase 6, platform and trust | 17 | the edge probe's findings; the 23 corpus errors |
| Phase 7, scope decisions | 7 | nothing decided yet |
| Phase 8, interface rework | 1 | R9 (blocks 1.0) |
| Phase 8.4, after 1.0 | 16 | eight items, one of them with seven parts |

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
      and `ROADMAPv2.md` becomes the roadmap (`docs/PROGRESSRULES.md` and
      `tests/test_roadmap_counts.py` follow it). **M**
      *Drafted 2026-11-29 (`docs/ROADMAPv2.md`, 8 phases, 90 items, a 99-row map from
      this file). Waiting for Leon: its 12 questions and the one and a half proposed
      closures. At the swap, `docs/PROGRESSRULES.md` needs its phase numbers rewritten.*
- [ ] **Tag 1.0,** after which versions follow the policy below.

Already landed: the MATLAB reference corpus checker (2026-11-28,
`tests/golden/test_matlab_reference.py`; it skips where `evans_reference.mat` is
absent, since that file stays out of git: *Changed 2026-11-20*, an academic
licence); the stability policy, stated in the README's and the site's
"Stability" sections, with the `.evx` round-trip test
(`tests/golden/test_model_compat.py`, frozen fixtures in `tests/fixtures/models/`);
numeric array writes in place (Phase 0); the startup-time and size budgets; the Mac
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

## Phase 1 — Everyday data work at the console ◐ **Core done 2026-10-28; 6 open**

The functions live in `src/evans/console/lib_*.py`, tests in
`tests/golden/test_lib_*.py`.

- [ ] `nextpow2` (listed in *Not in Evans*; `lib_signal.py` has a private `_nextpow2`
      that a console command can wrap). Found 2026-11-24 by the lab-report session, which
      used `2^ceil(log2(N))` instead. A new command, so after the 2026-11-26 hold. **S**

- [ ] A `cftool` curve-fitting GUI over `fit`. **L**
- [ ] `fit` with custom equations (`fittype('a*exp(b*x)')`); refused today. **M**
- [ ] `cellfun`/`arrayfun` with `'ErrorHandler'`; refused today. **S**
- [ ] `rng` seeds the generator, but the streams are not MATLAB's, so `rand` after
      `rng(0)` differs (the verification kit records MATLAB's streams). **M**
- [ ] `cd` lasts one run (noted with the file I/O work). Check against MATLAB, where it
      lasts until changed. R7 left it so; with a project open, a console line starts
      in the project folder. **S**

## Phase 2 — Simulink for daily use ◐ **Core done 2026-10-30; 28 open**

Tests: `tests/golden/test_sim_workspace.py`, `test_sim_library.py`,
`test_sim_editing.py`.

- [ ] **Cedric cannot see inside subsystems** (Leon, 2026-11-29): with the Model
      workspace inside a subsystem, asking Cedric about it directly gets an answer
      about the top level only. Cause: `ModelSource.describe` in
      `ui/assistant/sources.py` lists the root model's blocks and wires; a Subsystem's
      contents (its `model` parameter) are shortened by `_short` to a 60-character
      `repr`, and the source is never told which subsystem the canvas shows. Fix:
      describe the diagram the user is looking at first (its path, blocks, wires and
      its ports' names), then each subsystem recursively, indented and with a size
      cap, and say which level is on screen. Test: a model with a nested subsystem,
      the canvas inside it, and the context naming the inner blocks. **S**

**Engine and blocks**

- [ ] **Buses,** cut on purpose and to be reconsidered after Goto/From, which is
      done; nobody has reconsidered them yet. Decide, then build or drop. **M**
- [ ] `sim` given a model object returns the Python result, not the
      `SimulationOutput`-like struct that `sim('name')` returns (still so on
      2026-11-19, `lib_sim.f_sim`). *Found 2026-11-23: this is documented (help page
      `sim`) and relied on (`test_console_ui`, `test_sim_workspace`), so changing it
      breaks `r.t` and `r.trace('G')`. Decide first: keep it and say so in the
      "Not in Evans" page, or return the struct and keep the Python attributes on it.* **S**
- [ ] MIMO `linearize`. **M**
- [ ] Live parameter sliders during a run. **M**
- [ ] A user block API (an S-function equivalent). **M**
- [ ] The Fcn / MATLAB Function block: `persistent` gives no memory (it would update at
      every solver stage). **S–M**
- [ ] Memory needs its sample time stated; Simulink's inherits it. **S**
- [ ] Signal Builder takes typed points, not a graph editor. **M**
- [ ] Counter is Counter Limited only (no Counter Free-Running). **S**
- [ ] Data stores allow one writer per store, so a read feeding its own write is
      reported as an algebraic loop. **M**
- [ ] One control port per conditional subsystem (no enabled-and-triggered). **M**
- [ ] **Retry with the obvious fix instead of failing (Excel-style
      correction).** A block parameter that does not parse should be retried
      with the likely repair, the run should go on, and the Model tab should
      say what was changed. Seen 2026-11-18: a Repeating Sequence with
      `0, T_PWM/2, T_PWM` stopped the run with `CompileError ... not a MATLAB
      expression (expected ')', found ',')`; `[0, T_PWM/2, T_PWM]` was meant.
      Start with vector parameters (`kind="vector"`: bare comma or space list
      gets brackets) in `sim/workspace.py`, then see which other errors have
      one clear fix. Keep it narrow: only a repair with a single reading,
      and never one that changes a value. Show the correction in the bottom
      bar or the block's tooltip, and write the corrected text back only if
      the user accepts it, so a saved model stays as typed. A failure with no
      clear fix must still name the block and parameter, as now. Tests next to
      `tests/golden/test_sim_workspace.py`. **S–M**

**Speed.** Profiled 2026-11-27 on the four shipped examples, 10 s of
simulated time each, RK45: `dc_motor` 0.30 s, `cruise_control` 0.36 s,
`inverted_pendulum` 0.56 s, `pid_saturation` 2.95 s. Simulink runs models this
size in tens of milliseconds, so Evans is about 10–100× slower. The maths is
not the cost. Every block evaluation costs about 13 µs whatever the block does,
because each signal is a 1-element numpy array and numpy's ~1 µs per call
dominates: `np.atleast_1d` runs 650k times in one `pid_saturation` run,
`_Evaluator._inputs` (`sim/solver.py`) allocates `np.zeros` on every call,
`PortRef.__hash__` runs 590k times for the `_values` dict, and Saturation's
nested `np.where` costs ~9 µs to clip one number. Fcn blocks cost ~27 µs, since
they go through the full interpreter (`console/matlab_runtime.py`); in the
pendulum the one Fcn block is ~60% of the run. Each of the 2000 output points
is a full diagram sweep, which in the pendulum is most of the run (440 RHS
calls against ~2000 recording sweeps). Cython alone would not help: the cost is
thousands of tiny calls, not slow arithmetic. (`pid_saturation`'s 51
restarts were chattering in the limited Integrator, fixed 2026-11-28: 5
restarts, 2,195 RHS calls; see the history. `tools/sim_restarts.py` logs a
model's restarts.)

- [ ] **A benchmark to measure against:** `tools/profile_sim.py`, which times
      each example and counts block evaluations, sweeps and solver restarts, so
      every speed change below has a before and after. **S**
- [ ] **Quick wins in plain Python (expect 2–4×).** At compile time, give
      every signal a slot in one flat float array and give each block plan
      the indices of its inputs, so a sweep stops building lists, hashing
      `PortRef`s and allocating zeros. Drop the repeated
      `atleast_1d`/`asarray` where the block contract already guarantees
      arrays, and give scalar signals a float fast path in the hot blocks
      (Sum, Gain, Saturation, PID, TransferFcn, Integrator). Results must not
      change: the sim golden tests and `test_model_compat.py` are the check. **S–M**
- [ ] **Accelerator mode (expect 10–50×).** Compile the flattened diagram
      into one generated function per model: merge the linear blocks into one
      `dx = A @ x + B @ u`, translate Fcn expressions to numpy once instead of
      interpreting them on every step, and run the result under Numba with a
      solver loop that never returns to Python. Blocks that cannot be compiled
      (MATLAB Function, interpreted callbacks) fall back to today's path. Run
      it as a choice in the run settings, as Simulink does, until it matches the
      normal mode on every test. Needs a design pass on *opus* and its own
      session; do the quick wins first. **L**

**Subsystems.** Create Subsystem from Selection, Expand Subsystem, descending into one,
nested and conditional (enabled, triggered, action) subsystems exist
(`sim/blocks/subsystem.py`, `compile.flatten`). Not done:

- [ ] **Masks:** a parameter dialog for a subsystem, with its own variables (`gain`,
      `Ts`) used by the blocks inside, an icon or text on the block, and a
      documentation line. This is what makes a subsystem reusable. **M–L**
- [ ] **Block libraries and linked blocks:** save a subsystem to a library file, drag
      it into other models as a link, update every link when the library changes, and
      break a link. **M–L**
- [ ] **Referenced models** (Model block): run another `.evx` as a block, with its own
      run settings and a normal-mode/accelerated choice. **L**
- [ ] **Insert subsystem from `.evx`** (Leon's idea, 2026-11-11). Build a
      subsystem in its own `.evx` file, then insert it into other models
      (e.g. *Insert ▸ Subsystem from file…*). It arrives **read-only**: it
      runs and can be opened to look inside, but editing it is blocked. The
      first attempt to change it (a parameter, a block, a wire inside) shows
      a popup with two choices:
      - **Modify in place:** the inserted copy becomes this model's own
        subsystem, cut loose from the file, and the edit goes ahead.
      - **Overwrite original `name.evx`:** the edit goes back to the source
        file, so every model that uses it picks it up.

      *Decided 2026-11-11:*
      - **Live link.** A change to the source `.evx` reaches every model
        that uses it the next time that model is opened.
      - **Warn when editing a source.** Opening the source `.evx` itself and
        changing it shows "This model is a subsystem in `name.evx`,
        `name2.evx`, … Are you sure you want to change it?". That needs Evans
        to know who uses a file: keep an index of links (written whenever a
        model with linked subsystems is saved, in app data), since a source
        file cannot know its users by itself. Say "used by models Evans has
        seen" if the list may be incomplete.
      - **Missing source.** The block shows a large, unmistakable "Subsystem
        source missing" error (the model refuses to run), and its
        properties give the full path it was last found at and the file's
        name, so it can be found or relinked.

      Saving the model keeps the link by path, relative to the model where
      possible, as script links will. Show the source file's name on the
      block. This is a simpler,
      file-based take on the two items above (linked library blocks,
      referenced models), so build it with them in mind, or instead of the
      library half. **M–L**
- [ ] **Atomic subsystems** and a subsystem-level sample time, which Simulink has and
      Evans flattens away. **M**
- [ ] **Variant subsystems** and **function-call subsystems.** **M each**
- [ ] **Port handling:** name the ports from the Inport/Outport blocks, reorder them,
      show the names on the block, and keep the wires when a port is added or removed.
      **S–M**
- [ ] **Stable signal names across a subsystem edit** (renaming or moving a block
      inside it keeps the wire names; wire names already pass through flattening since
      2026-11-09). **S**

**Editor and scope**

- [ ] **Automatic block layout that is genuinely good.** Added 2026-11-18 by Leon:
      block placement is one of the biggest complaints of Simulink users, so
      this should be a reason to pick Evans. Today the canvas has only manual
      helpers (`ui/sim/arrange.py`: Fit, Align row, Align column, Space) and a
      wire router (`route` in `ui/sim/items.py`). Wanted:
      - **Arrange model** (one command, one undo step) that lays a diagram out
        the way an engineer would draw it: signal flow left to right, the
        forward path on one straight line, feedback paths routed below it
        and back, sources at the left and sinks (Scope, To Workspace, Out) at
        the right, few wire crossings and few bends, aligned ports so that
        straight wires are straight, even spacing that leaves room for
        labels. A layered (Sugiyama-style) layout with the feedback edges
        reversed is the likely start; judge it on the shipped examples and
        the course models, not on random graphs.
      - **Arrange selection**: the same for selected blocks only, leaving the
        rest where it is.
      - **Gentle placement while editing:** a block added from the palette,
        quick insert (R6) or a dropped wire lands where it belongs next to
        what it connects to, without moving anything the user placed.
      - **Models built without positions** (console `add_block`, code-first
        models, a later `.slx` import) get a good layout automatically.
      - Subsystems are laid out per level; their port order follows the
        layout.
      Must never move a block the user has pinned or placed unless they asked
      for an arrange. Tests: crossings, bends and overlap counts on the
      examples (no overlaps, no more crossings than a hand-drawn reference),
      and stability (arranging twice changes nothing). Worth a design pass on
      *opus* first; it touches `sim/model.py` positions, `ui/sim/canvas.py`
      and the router. **L**
- [ ] **Scope scaling** (`ui/sim/scope.py`): manual and auto axis limits, a
      per-channel offset/scale, log axes, linked time axes across scopes, zoom to a
      box, and a "fit" and "reset" button. **M**
- [ ] **Scope look:** line width, colour and style per channel, markers, legend
      position, grid, and a title, saved in the model like Simulink's scope settings.
      Plain measurement readouts (cursors with a delta between two, min/max/mean/
      peak-to-peak over a time range). **M**
- [ ] **Scope hand-off to the console:** send the plotted channels to the workspace as
      a `timeseries` or struct, and "open as a figure" to continue editing it with
      console plot commands. **S–M**

## Phase 3 — Plotting ◐ **Core done 2026-11-03; 6 open**

Plot functions: `console/lib_plot.py`; 2-D drawn by pyqtgraph
(`ui/console/figure_view.py`), 3-D, pies, PDF/EPS by matplotlib
(`console/figure_mpl.py`). Tests: `tests/golden/test_lib_plot.py`, `test_plot_ui.py`.

- [ ] Handle graphics: `h = plot(...)` and `set(h, …)`/`h.Color = …`,
      `cb.Label.String`. Every plot function returns nothing useful (`h = plot(1:3)` is a
      `double` on 2026-11-19); properties go in as name-value pairs. **L**
- [ ] `imread`, into `uint8` arrays. **S**
- [ ] Nichols plot in the analysis tabs (`ui/tabs/frequency_tab.py`): a **K sweep**
      option (vary the loop gain and watch the curve shift up and down) and a **show
      M-circles** option on the Nichols view. Added 2026-11-13. **S–M** *Found
      2026-11-19:* the Frequency tab's "M-circles / M-contours" checkbox, on the Nyquist
      sub-tab, already draws the M-contours on the Nichols chart as well; what is left is
      a control on the Nichols view itself and the K sweep. (The Design tab's Gain view
      has *Set K for peak of T*, 0.29.1, and the console has `mtune`, 0.29.0.)
- [ ] `[az, el] = view` does not read the mouse's angle back on 3-D axes. **S**
- [ ] `legend` honours only the four corners of `'Location'`. **S**
- [ ] **TeX text in labels.** MATLAB's default text interpreter is `'tex'`, so
      `ylabel('\alpha (rad)')` shows a Greek α and `legend('\alpha_c')` a subscript c.
      Evans prints the string as typed, in both the saved figures
      (`console/figure_mpl.py`: titles, axis labels, legend, `_Painter._text`) and the
      on-screen ones (`ui/console/figure_view.py`; not yet checked). Needs one TeX
      subset to matplotlib-mathtext translator (`\alpha`…, `_x`, `^x`, `\it`, `\bf`)
      shared by both paths, and the `'Interpreter'` option (`'tex'`, `'latex'`, `'none'`).
      Found 2026-11-24 by the lab-report session (workaround: plain-text labels).
      A fix to the output of existing commands, but it touches both renderers, so the
      2026-11-26 hold applies until Leon says it is a bug fix. **M**

## Phase 4 — Running other people's MATLAB code ◐ **Core done 2026-11-09; 13 open**

Everything planned here was built 2026-11-09 to 2026-11-11 (history, part 4). These
are the parts the done items left out. Names that are simply missing are listed on the
"Not in Evans" help page (`console/matlab_names.py`), and the corpus's list is in
Phase 6.

- [ ] **Control and data functions the probe met** (found by the edge probe, 2026-11-29;
      each is missing, on the "Not in Evans" page): `lyap`, `care`, `dare` (scipy has
      the solvers; the work is MATLAB's argument forms and `[X, L, G]` outputs),
      `sigma` (singular values over frequency, a plot as well), `residue`, `zp2tf`,
      `tf2zp` (each a few lines over `numpy`/`scipy.signal`), `accumarray` and `histc`
      (the data ones: `accumarray` has many forms, `histc` is `histcounts` with MATLAB's
      edge rules). Under the feature freeze none is started. **M** (the control ones S
      each, `accumarray` M)
- [ ] `eval` inside a function reads variables but cannot set them, and `evalin` takes
      `'base'` only (the verification kit needs both). **M**
- [ ] Integer types: integer-valued `containers.Map` keys (still stored as
      doubles), integer N-D arrays. **S–M**
- [ ] `containers.Map`: `copy`, `Map` arrays, key types other than text and double. **S**
- [ ] Tables and dates: time zones, `categorical` (also in the corpus list), `stack`/`unstack`,
      `retime`/`synchronize`, matrix-valued variables, `fitlm` interactions, a
      datetime's two-line display, `plot` of a datetime axis. **L**
- [ ] String arrays: assigning into one keeps cell rules; `missing`, `<missing>` and
      `strings(n)`; string `.^`/`*` errors only name the operator. **S–M**
- [ ] N-D arrays: most functions outside the list built for N-D see the `A(:,:)` view.
      **M**
- [ ] `classdef`: arrays of objects, `subsref`/`subsasgn`, property validation,
      `dynamicprops`, `@Class` and `+pkg` folders. **L**
- [ ] Sparse: function handles as `A` in the iterative solvers and `eigs`; `lsqr`,
      `ilu`, `ichol`. **M**
- [ ] `.mat` v7.3: tables, function handles and classes in a MATLAB-written file are
      skipped with a warning. **M**
- [ ] Open the `.mat` v7.3 files and `.mlx` files Evans writes in MATLAB itself; both
      writers follow MATLAB's documented layout and are untested there (the
      verification kit covers both, Phase 6). **S**
- [ ] `msgbox` waits until closed, unlike MATLAB's. **S**
- [ ] **`bode`, `nyquist` and `nichols` cannot plot a MIMO model** (found 2026-11-29,
      fixing the MIMO outputs): `bode(G)` of a 2×2 model stops with "plotting a MIMO
      model is not supported in Evans". MATLAB draws an ny×nu grid of panels (one
      curve per input/output pair; `nyquist` and `nichols` likewise). With outputs,
      `[m, p, w] = bode(G, w)` works and is `ny×nu×N`. Evans has no multi-panel
      figure for this yet, and a system cannot be indexed (`G(1,2)` is "Indexing
      into a system is not supported"), so there is no way to plot one pair. **M**

## Phase 5 — Hardware, identification, symbolic leftovers ○ **Not started; 4 open**

These cover a large share of private use (Arduino, motors, drones) and of small-firm control
work.

- [ ] `serialport`, `readline`, `write`, `flush`, `configureTerminator` over pyserial
      (a new dependency), with a live-plot recipe. **S–M**
- [ ] System identification from measured data to a model and then to `pidtune`:
      `iddata`, `tfest`, `arx`, `ssest`, `compare`, `procest`. Start with `tfest`
      from step and frequency data by least squares. **M** for that, **L** for the
      rest.
- [ ] Symbolic: `dsolve` and symbolic functions (`syms y(t)`), `ztrans`/`iztrans`,
      `fourier`/`ifourier`. Symbolic functions are the hard part. **M**
- [ ] Simulink hardware blocks (serial in/out) and real-time pacing of a run. **L**

## Phase 6 — Platform and trust ◐ **Core done 2026-11-11; 17 open**

**Distribution** (see the 1.0 decisions above)

- [ ] A Linux build (AppImage or a `.deb`). CI already tests on Ubuntu. **M**
      *Decided 2026-11-11: not for 1.0.*
- [ ] macOS notarisation, and an Intel build if anyone asks. **M** *Decided 2026-11-11:
      not for 1.0.*
- [ ] Windows code signing through the SignPath Foundation (free only, decided
      2026-11-11): Leon applies, then wire it into CI. If declined, stay unsigned. **S–M**
- [ ] Mac self-update: a helper that waits for Evans to quit, swaps the `.app` and
      relaunches. Needs notarisation first (with CI's ad hoc signature Gatekeeper
      quarantines a downloaded replacement). Order: notarisation, then the helper, then
      the `.dmg` checksum check. **M**

**Finding bugs without a sweep** (decided with Leon 2026-11-28). Every bug found
on 2026-11-24 to 2026-11-28 came from running something against an expected
answer, none from reading code. So bug-finding runs: a script that costs no
tokens, tests that keep the docs honest, and help-page batches that compare
with MATLAB. *Decided:* no scheduled LLM agents that read code or docs looking
for bugs.

- [ ] **Fix what the edge probe finds** (`tools/probe_edges.py`, written
      2026-11-28). It calls every console function with awkward inputs (none, too
      many, empty, text, cells, complex, NaN, integer and single, odd `dim`) and
      lists each raw Python error that reaches the user. Fix its findings in
      batches by area, then make a clean run part of the release checks: a slow
      test, or a step before tagging. **M**
      *First run, 2026-11-28 (0.30.7):* 719 functions, 18,648 calls; **320
      functions leak, 1,148 distinct errors.** About 60% are one cause: a
      `float()`/`int()` conversion of an argument of the wrong type (a struct, a
      cell, text, `NaN`, complex) inside the library function, which reaches the
      user as "float() argument must be…" or "could not convert string to
      float". The inputs that trip most functions are `struct('a',1)` (175),
      `{1,'a'}` (163), `2+1i` (120), `NaN` (114), `'all'` as `dim` (100) and text
      (98). Suggested order:
      1. One general layer in `friendly()`: a conversion error inside a library
         call becomes a MATLAB-style "invalid input type" error naming the
         function, with its own identifier. The probe lists these apart as
         "generic", so the cases where MATLAB would *accept* the input stay
         visible (`zeros([])` is `[]` in MATLAB; text is often its codes).
      2. Shared argument handling: a `dim` helper (positive whole number or
         `'all'`) and a size-argument helper (`zeros([])`, `zeros([1;2;3])`),
         used by every function that takes them.
      3. The rest by area (signal, control, linear algebra, text), as batches.
      *Steps 1 and 2 done 2026-11-28* (`docs/HISTORY.md`, part 4, Phase 6): the
      generic layer in `friendly()` (`Evans:invalidInputType`,
      `Evans:invalidInputValue`), `dim_arg()` and the size helper. Probe after:
      **153 functions leak, 880 raw errors (330 distinct)**, was 320 and 1,931
      (1,148); **948 generic (748 distinct, in 230 functions)**, listed apart.
      *Step 3 done 2026-11-28* (history, part 4, Phase 6): **no raw errors left**
      (was 880, 330 distinct, in 153 functions); 848 generic (673 distinct, in
      208 functions). Wrong answers found on the way are fixed (`ss(3)` was a
      number, `norm(x, 'abc')`, `struct('a')`, `v({1})`, `'abc' + {1}`, `~{1}`).
      *Step 4, first half done 2026-11-29* (history, part 4, Phase 6): **the release
      check.** `tests/golden/test_edge_probe.py::test_the_probe_finds_no_raw_errors_in_any_function`
      runs the probe over every function (730 functions, 18,956 calls, **about 10
      s**, so it is in the normal suite, not a separate step) and fails on any raw
      Python error, with the MATLAB line that reproduces it. A new function that
      leaks one fails the suite; no step before tagging is needed. The probe now
      reads **0 raw errors** (3 on the day's first run: `complex(struct)`,
      `weekday` with a vector format, and `eval('abc')` under `python -m pytest`,
      where `_caller_frame` took `<frozen runpy>` for MATLAB code); **847 generic
      (674 distinct, in 211 functions)**, was 860 (682, 211) at the start of the day.
      *Second half, the generic list reviewed* (about 160 functions with a
      non-struct, non-cell input; the struct and cell cases are errors in MATLAB
      too). Most of what is left is MATLAB's own error as well (`hann('abc')`,
      `jet(NaN)`, `title(NaN)`, `tril(3, 'abc')`, a `dim` of `'all'` for
      `cumsum`, `sort`, `fft`, `diff`). The cases where MATLAB answers were fixed,
      with wrong answers found on the way (tests at the end of
      `tests/golden/test_confident_liars.py`): `sprintf('%d', Inf)` was `inf`
      (and `mat2str([1 Inf NaN])` was `[1 inf nan]`, `mat2str(1+2i)` was
      `(1+2j)`); `min`/`max` of a matrix returned NaN where a column or row had
      one (`min([4 NaN; 1 5])` was `[1 NaN]`); `round(2.5+3.5i)` dropped the
      imaginary part; `polyder` and `polyint` dropped it too; `roots(2+1i)` and
      `polyder(2+1i)` errored; `int2str(NaN)`, `int2str('a')` errored;
      `sort(['b';'a'])` did not sort; `inv(tf(...))` and `inv(ss(...))` ended in
      numpy's dtype error (now the inverse model); `mod`/`rem` of complex ended
      in numpy's `ufunc` message; `max(A, [], 'omitnan')` was refused (the flag
      is accepted; `'includenan'` says it is not supported).
      **Left, by area** (MATLAB's behaviour uncertain, or a missing feature, not a
      crash; the cases where MATLAB accepts an input and Evans erred were fixed
      2026-11-29, see below): *elementwise*: `sqrt('a')`, `exp`, `sin`, `cos`,
      `sign`, `log`, `angle` of char are refused (decided in 0.30.x from the
      recording; check against R2023a at the school computer), `char(NaN)` and
      `char(65+1i)`, `atan2`/`hypot` of char. *Linear algebra*: `logspace` with a
      complex end point. *Missing functions* the review met: `and`, `colon`
      (the rest are in the Phase 4 item "Control and data functions the probe
      met"). *Control*: `inv` of a MIMO `tf` goes through state space (the result
      is a `tf` again, fine, but a `zpk` comes back as `tf`). Each is a small item
      for the help-page batches or a later function batch; under the feature
      freeze none is started.
      *Tier 2 done 2026-11-29* (history, part 4, Phase 6): `max`/`min` with a
      vector `dim` and `'includenan'` (and `max(NaN, 1)` was NaN, MATLAB 1),
      `cumsum`/`cumprod` with `'reverse'`/`'forward'`, new `cummax`/`cummin`,
      `mode(x, 'all')` and a vector `dim`, `linspace` with vector end points,
      `repmat` of char with a row count, `nonzeros` of text, `asin(2)`/`acos(2)`
      (were NaN, MATLAB complex), and the new functions `range`, `rms`, `bounds`,
      `vecnorm`, `normalize`, `rescale`, `sec`, `csc`, `cot`, `asinh`, `acosh`,
      `atanh`, `sind`, `cosd`, `tand`, `expm1`, `log1p`. Probe: 764 functions, 0 raw
      errors, 852 generic (685 distinct, in 216 functions), was 745 functions and
      859 (686, 215).
      **What stays open here:** the "left" list above, and re-running the probe at
      each release (the test does it).
- [ ] **Docs kept current by tests.** Close the gaps the tests leave: every
      callable name has a help page or is on a shrinking allowed list
      (`docs/HELP_GAPS.md` ranks the 191 without one); every module under
      `src/evans/` is named in `docs/CODEMAP.md`. At each release, compare that
      release's diff with the docs it touches. **S**
- [ ] **Help-page batches, one a week.** Write the next pages from
      `docs/HELP_GAPS.md` with Sonnet, running each example and edge case and
      checking it against MATLAB's documentation; each batch's bugs go into this
      roadmap. This found the 0.30.5 to 0.30.7 bugs. **S each**

**Autosave leftovers** (`ui/recovery.py`)

- [ ] Recovery does not cover the workspace (a `save` of it can be large and not every
      value can be written), does not copy on an edit pause (only on the timer), and the
      dialog cannot restore the earlier model copies it keeps. **M**

**The MATLAB reference corpus.** `tools/matlab_reference/evans_reference.mat` holds
MATLAB R2023a's answers to the 496 probes in `evans_reference.m`; 424 of 492 usable
probes agreed on 2026-11-14 and the 32 silent wrong answers among the rest were fixed
2026-11-18 (history, part 4). Since 2026-11-28 `tests/golden/test_matlab_reference.py`
replays them all (it skips without the `.mat`); its `KNOWN` list holds the 6 probes
that still differ (445, 453, 472, 476, 477, 496), and fixing one means taking it off that list.

- [ ] **Record again at the school computer:** probes 472, 476, 477 with
      MOSEK off the path (check with `which quadprog`); `filtfilt` (460)
      and `decimate` (470) with longer inputs, since MATLAB rejected the
      short ones; and run `which sum` to rule out a shadowing `sum` on that
      machine (the integer `sum`/`prod` fix of 2026-11-18 was settled from the
      recording; history, part 4). **S**
      The checker lists 472, 476 and 477 as known differences; 460 and 470 agree
      there, since MATLAB and Evans both reject the short inputs.
      *2026-11-14: kit built, waiting to be run.* One run covers all of
      this and much more: `tools/matlab_reference/verif/build_verif.py`
      writes `~/Desktop/EvansVerif` (README inside; `run_evans_verify`,
      hours, resumable, skips anything that hangs, takes everything
      outside matlabroot off the path, ends in `EvansVerif_results.zip`).
      It records ~34,700 probe groups (the 496 above, follow-ups to all
      68 differences, every help-page example, ~1,400 snippets harvested
      from `tests/`, and grids: elementwise functions x inputs, class
      combination table, reductions x dims/flags, sprintf/num2str/display
      formats, text functions, 35 systems x ~100 control calls, signal,
      optimisation/ODE, dates/tables/JSON, files on fixtures, plots with
      axes limits/ticks and PNGs, rng streams), each step's printed text,
      error id/message, warning and every variable it changed; `which
      -all`/nargin for ~1,200 names; 102 Simulink models (every block
      type, solver settings, conditional subsystems, the examples) saved
      as .slx/.mdl with logged signals and library block defaults; .mat
      in v4/v6/v7/v7.3 both ways and .mlx both ways. The Evans side of
      each Simulink case is in `verif/built/cases_evans.json`. A
      self-check at the start falls back to a simpler recorder if the
      main one misbehaves on that MATLAB. Not testable here beyond a dry
      run inside Evans (no MATLAB on this machine).
      *Decided 2026-11-20:* `evans_reference.mat` and the whole `verif/` folder stay
      local and out of git (recordings from an academic MATLAB licence); both are in
      `.gitignore`. Back them up yourself, since git no longer holds them.
- [ ] **MATLAB answers, Evans raises an error: 3 probes left of 23.** **M**
      *(21 were fixed 2026-11-28: the missing functions, outputs and calling
      forms; see history, Phase 6.)* Left on the checker's list on purpose:
      - `categorical` (496): part of the tables work in Phase 4.
      - Time delays, `'InputDelay'` (445) and `'OutputDelay'` (453): a feature
        of its own.
- [ ] **N-D cells and empties, what is left** (from the empty-cell work, 2026-11-29):
      `[c, c]` of two N-D empty cells (`cell(2, 0, 3)`) is 2×0 where MATLAB says
      2×0×6, and `cell(2, 0, 3)'` answers 0×2 where MATLAB stops ("Transpose on
      ND array is not defined"). `repmat`, `circshift`, `sort` and the flips of an
      N-D cell or struct array stop with "not supported in Evans" (they answered
      with a wrong numeric array before); `repmat` of a cell into a third
      dimension is the same. **S**
- [ ] **`save` writes only numbers, text, cells and structs** (found 2026-11-29): a
      function handle, table, datetime, duration, map or LTI model is skipped
      with a warning per variable ("Variable 'f' of class 'function_handle' was
      not saved…"; a single variable named on its own still stops with "Cannot
      save variable"). MATLAB saves them all; the files `save` writes cannot hold
      them yet. **M**
- [ ] **Char matrices, what is left** (from the silent-wrong-answers fixes,
      2026-11-18): `strvcat` (a missing function, left for after the feature
      freeze) and char matrices inside other functions. `char(a, b)` was fixed
      2026-11-28. **S–M**
- [ ] **Found while dry-running the kit inside Evans (2026-11-14).** The harness is
      ordinary MATLAB, and Evans could not run it: **M**
      - Missing, still: `setappdata`/`getappdata`, `onCleanup`, `evalc`, `zip`,
        `findall`, `allchild`. (Done 2026-11-29: `mfilename`, `tempdir`,
        `filesep`, `assignin` for `'base'`, `lastwarn`, `getReport` (basic),
        `path`/`pathsep`, `matlabroot`, `version`, `ver`.)
      - `evalin` beyond `'base'`, `assignin('caller', ...)` from inside a function,
        and `eval` assigning inside a function (Phase 4): Evans has no caller
        frame whose variables it can write.
      - `getReport` is the basic `Error: message` form: no stack, since Evans
        keeps none; `warning` does not yet honour `warning('off', id)` and
        `lastwarn` only sees the script's own `warning(...)` calls.
      - (`save` inside a function, `toc(t0)`, `[c{:}]` of structs and
        `d.bytes / 1e6` on an empty `dir` were fixed 2026-11-28.)

**Help coverage**

- [ ] Help pages for the remaining callable names (216 on 2026-11-24) that have none (found 2026-11-24 by
      comparing the runtime's `f_*` methods and `api._GROUPS` with `help.topics()`):
      rank 1, 25 names the site or README advertises (`fft`, `filter`, `butter`,
      `ode45`, `fzero`, `save`, `load`, `cd`, `pwd`, `addpath`, `findpeaks`…); rank 2,
      116 course and teaching staples (elementary maths, types and tests, errors,
      strings, filters, ODE and optimisation, control plots); rank 3, 75 others
      (operator forms, colormaps, constants, dates). Full ranked list by category in
      [`docs/HELP_GAPS.md`](HELP_GAPS.md) (released as 0.30.4). Docs only, in batches of 15, each page verified by running
      its example. **M** *Batches 1 and 2 done 2026-11-24: all 25 rank-1 pages (batch 1: `fft`, `ifft`,
      `filter`, `freqz`, `findpeaks`, `butter`, `cheby1`, `ellip`, `interp1`, `trapz`,
      `ode45`, `fzero`, `fminsearch`, `save`, `load`; batch 2: `cd`, `pwd`, `addpath`,
      `all`, `ceil`, `log10`, `log2`, `gt`, `nan`, `struct2table`). 191 names left:
      rank 2, 116; rank 3, 75.*

**Tools**

- [ ] A profiler (`profile on/off/viewer`), `publish` for plain `.m` files to HTML/PDF,
      and git status in the file browser. **M each**
- [ ] The `B905` audit (`zip(..., strict=True)`, switched off in `pyproject.toml`): a
      per-site check of about fifteen calls, mostly in the solver, where a length
      mismatch between ports and widths would be a real bug. **S**

## Phase 7 — Scope decisions before any large build ○ **Nothing decided; 7 open**

Each of these is a project of its own. Decide whether each is in scope before starting
it.

- [ ] **Physical (acausal) modelling.** This is the one large gap that keeps the Model tab
      from replacing Simulink at work. Options: embed OpenModelica through FMI, write
      a small Simscape-like electrical/mechanical library on the existing DAE
      solver, or leave it out and say so. **L**
- [ ] **FMU import/export (FMI 2/3).** FMU import would let Modelica plants run on the
      canvas. **L**
- [ ] **`.slx`/`.mdl` import.** Even a partial import of the common blocks would let
      a colleague's model open. Its PreLoadFcn/InitFcn callbacks map onto model
      scripts (Phase 2) when they only call scripts. **L**
- [ ] **Code-first models** (`m = Model(); m.add(…)`), round-tripping with the canvas
      (from the v2 plan's backlog, after bdsim). **M–L**
- [ ] **A browser build** through Pyodide: the Qt-free core in a web page, nothing to
      install (from the v2 plan's backlog). **L**
- [ ] **Stateflow-like state machines, code generation, MPC, H∞/μ, an App
      Designer equivalent.** Likely out of scope for the target users; recorded so
      the decision is explicit. **L each**
- [ ] **An extension mechanism:** user toolboxes on the path, and a place to share
      them. **L**

## Phase 8 — Interface rework before 1.0 ◐ **R0 to R8 done; 1 open (R9); blocks 1.0**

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

Still open, ask Leon before building (none of them blocks packages R0 to R9):

- *Answered 2026-11-28:* the project file's extension is `.evproj`.
- Whether the script editor should sit above the command window instead of on its own
  tab. Not in this phase.
- Removing the *Compute* buttons on the Time and Frequency workflow panes so they
  update live. Not in this phase.
- Requirement regions (overshoot, settling time) shaded on the panes. After 1.0.
- Dragging poles and zeros directly on the pane grid's root locus and Bode. After
  1.0; until then the Design tab keeps its own small root locus as the drag surface.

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

### 8.3 Packages

Order: R7 and R8 (done) → R9 (R6d, added 2026-11-19 after R6c, is done: `docs/HISTORY.md`, part 6).

- [x] **R7 — Projects as folders.** Done 2026-11-28; the spec and what was found
  building it are in `docs/HISTORY.md`, part 6.

- [x] **R8 — Start page.** Done 2026-11-29; the spec and what was found building it
  are in `docs/HISTORY.md`, part 6.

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
    `docs/HISTORY.md` part 6. **Not done: new screenshots** (`docs/theme-day.png`,
    `docs/theme-night.png`, the site's) need a real screen. The site has no separate
    page on projects: they are a section of the tour.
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

*Closed 2026-11-29 (assumptions.md, 4):* Reduced motion is a preference, Edit ▸
Preferences ▸ Appearance ▸ Reduce motion (`persist.reduce_motion`, key
`appearance/reduceMotion`, off by default). It makes the search field open and close
at once. Where the installed Qt has `QAccessibilityHints.motionPreference` (not in
PySide6 6.10.2) the system's setting is the default.

### 8.4 After 1.0 (recorded so they are not lost; 16 open)

- [ ] **A command line for scripts and for AI tools** (recorded 2026-11-24; a new
      feature, so not before the 2026-11-26 hold lapses). Evans's engine already runs
      without a window: `Interpreter.run(source)` returns a `Result` (output, value,
      error), `SimModel.load` and `solver.simulate` run `.evx` models, and
      `--check` runs offscreen. What is missing is the packaging. In this order, one
      session each; the first two are one PR. **M** then **L**
      1. `evans run script.m`, `evans eval "expr"`, `evans sim model.evx --stop T --out
         result.json`: JSON output, exit codes, `--save-figs dir/` (PNG/PDF through
         `figure_mpl`). A console entry point in `pyproject.toml`, since the Windows exe
         is windowed. Find out first which `lib_*` commands assume a window (the hooks
         `close_figures`, `figure_open` and `simulink` default to `None`).
      2. A help page, tests, the README counts, `CHANGELOG.md` and the patch notes.
      3. A persistent session (`evans serve`: one `Interpreter` behind a local socket or
         stdio loop, so numpy/scipy/control load once) with a thin client.
      4. An MCP server over the same session: tools `eval`, `load_model`, `simulate`,
         `get_workspace`, `help`; the help pages double as tool docs.
      5. Optional, last: drive the running window (a `QLocalServer` in the GUI process,
         commands moved onto the Qt thread). Skip unless someone wants to watch the canvas.
      Cost guess, 2026-11-24: 1+2 about 20-40% of one 5 h window, 3+4 as much again.
      Prompted by the ECN lab report, which a throwaway runner covers without this.

- [ ] **A visual marker for the active pane** (`PaneGrid.active_index`, R5); *Show
      Bode* only says "Pane 2: Bode" in the status bar. *Decided 2026-11-23: not now.*
      With several panes up the user is working in all of them, so a mark is not
      needed yet. No date set; revisit if someone asks which pane a command went to. **S**
- [ ] Poles, zeros and gain dragged directly on the pane grid's root locus and Bode
      panes, replacing the small locus inside the Design tab. **L**
- [ ] Design requirements (overshoot, settling time, damping, margins) entered in
      the Design tab and drawn as shaded regions on every pane they apply to. **M–L**
- [ ] The script editor above the command window in one view. **M**
- [ ] The Time and Frequency workflow panes update live; their *Compute* buttons
      go. **S–M**
- [ ] Snapshots saved in the project (an optional `"snapshots"` list in
      `loop.json`; additive, so no format version change). **S–M**
- [ ] A check, with a few real students, of what they try first on the Start page
      and where they get stuck. **S**
- [ ] Limits tuning (0.30.0) follow-ups, in this order. **S–M** each.
  - [ ] An **undershoot** limit: a zone below 0 at the start of the step plot, for
        plants with an inverse response.
  - [ ] A **peak control effort** limit |u|: needs the control signal's own plot (or an
        overlay on the step pane), and is the practical limit for actuator saturation.
  - [ ] Delay time (50 %) and peak time limits (a vertical zone before that time).
  - [ ] Peak sensitivity Ms and peak of T as limits, drawn as an M-contour on the
        Nichols view (reuses `mtune`).
  - [ ] Disturbance rejection (largest output deviation after a load step) and a
        noise-gain / bandwidth cap that keeps the derivative term sane.
  - [ ] Run the search on a worker thread: it takes 3–4 s and freezes the window.
  - [ ] Remember the ticked limits in the project file.

---

## Questions for Leon

None open.

*Answered 2026-11-29 and moved into the items:* the corpus's open findings do not block
1.0. *Assumed 2026-11-29 (assumptions.md): no. They ship as "Known limitations" in the
README and on the site's issues page (`categorical`; the `'InputDelay'` and
`'OutputDelay'` delays; the three tolerance differences (`ode45`, `margin`/`allmargin`, `stepinfo`, 2 % in the
reference test); the three optimisation probes (`linprog`, `quadprog`, `intlinprog`,
recorded with MOSEK on the path, awaiting re-recording, not compared yet); MIMO bode, nyquist and nichols
not drawn; the Phase 4 gaps), and are fixed in 1.x.* **Confirmed by Leon 2026-11-29.**

*Answered 2026-11-20 and moved into the items:* R6d starts with a diagnosis; the
reference results stay local and are git-ignored (academic licence).
