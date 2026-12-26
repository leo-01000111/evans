# Evans roadmap, v2 (after 1.0)

The plan after 1.0. Written 2026-11-29 from every item still open in `docs/ROADMAP.md`
(v1), which was the road to 1.0. The same day v1 was trimmed to what blocks 1.0.0
(R9 and the tag); everything else lives here. At the 1.0 tag, v1 moves to
`docs/HISTORY.md` and this file becomes `docs/ROADMAP.md`. What was built, and why, is in
`docs/HISTORY.md`; where the code is, in `docs/CODEMAP.md`. The appendix maps every v1
item to its place here; v1's text before the trim is in git (the commit before "Roadmap
trimmed to the road to 1.0").

## What Evans is after 1.0

Evans is a control-systems workbench: an analysis workspace, a MATLAB-compatible console
and a block-diagram simulator, in one free program. 1.0 says you can build on it without
it breaking under you. After 1.0 the work is to make it more useful, in this order of
users:

1. **Students in control courses.** They type a plant, look at its responses, design a
   controller and write a lab report. This comes first.
2. **People running someone else's MATLAB code:** a lecturer's script, a colleague's
   function, a downloaded example. It should run, or stop with a clear error.
3. **People using the Model tab the way they use Simulink:** larger models, run often.

What carries over from 1.0, unchanged:

- **No silent wrong answers.** A wrong result jumps the queue, always.
- **MATLAB-compatible where it says it is.** Where Evans differs on purpose, the help
  page says so.
- **The stability policy** (README, "Stability"): model files, console behaviour and
  settings keep working across 1.x; only 2.0 may break them.
- **A Qt-free core.** The console, the solver and the model files run without a window.
- **Honest limits.** What does not work is on the README's *Known limitations* list and
  the "Not in Evans" help page, not hidden.

## How this file is kept

- **Only open work lives here,** as `[ ]` items. A done item's text and notes move to
  `docs/HISTORY.md` and the item leaves this file.
- **Nothing open hides behind a tick.** A finished item that left a part unbuilt keeps
  that part here as its own `[ ]` item.
- **Every phase heading counts its `[ ]` items,** and the "At a glance" table repeats
  the counts.
- **Decisions are marked *Decided* with a date** and are not reopened in a coding
  session. Questions waiting for Leon are in the last section; an item that waits on
  one says "waits on Q*n*".
- **Items carry an id** (`2.4`) so the history, commits and the appendix can name them.
  Ids are not reused when an item leaves.
- `docs/PROGRESSRULES.md` picks the next item. Its tiers read as follows here: tier 1
  (silent wrong answers) and tier 2 (raw errors) are Phase 1, wherever they are found;
  tier 3 (what blocks 1.0) is gone; the rest follows the release plan below.

Sizes: **S** under a day, **M** a few days, **L** a week or more.

## Standing decisions carried over from v1

These bind the work in every phase below. They were *Decided* in v1 and are not reopened
in a coding session.

- **Interface (Leon, 2026-11-16, v1 8.1).** Analyse, Model and Console stay three
  separate workspaces on the rail, no merged shell. Each has one right-hand side panel
  with tabs and **Cedric is always its last tab** (Analyse: Loop, Design, Cedric; Model:
  Properties, Cedric; Console: Workspace, History, Cedric). "Loop" is the loop editor in
  the Analyse panel; "Model" means only the block-diagram workspace. There is no Apps
  menu: Control System Designer and PID Tuner are the Design tab, and the LTI Viewer
  dissolved into the panes (`ltiview`, `sisotool` and `pidtuner` still work typed at the
  console). The menu bar is File, Edit, View, Help. The stability lamp and margins live in
  the per-workspace bottom bar. Search (Ctrl+K) ranks the current workspace's actions
  first and does not filter; other workspaces' actions come under "Go to". The scope opens
  in its own window by default, with Dock and Undock and a preference. Projects are
  folders of ordinary files with a small `.evproj` file; working without one stays
  possible. The design system (`ui/theme.py`, `ui/design.py`, the Holding Point system:
  no new colours, no rounded corners, no gradients) is untouched.
- **Rules for every UI package (v1 8.2).** One package per session; the area's tests,
  `ruff check .`, then the full suite once before the commit. Anything that asks the user
  goes through a small method tests can patch (offscreen Qt fails on an unanswered modal).
  Persisted settings go through `ui/persist.py`; a renamed key is migrated, never dropped;
  window layout keys live in `MainWindow._settings()` and preferences in
  `persist.settings()`. Labels in sentence case, no emoji or pictograms, shortcuts through
  `keys.label(...)`, an accessible name on every new control. Colours and spacing only
  from `theme.tokens()` and `ui/design.py`; computing panels use `GuardedPanel`. The
  minimum window must still fit 1280x720 (`tests/golden/test_ui_layout.py`). Side-panel
  content that can grow goes in a `QScrollArea`; a test that changes the shared window
  puts it back. Never hold a stale `CourseArchitecture`: `MainWindow._new_session` shows
  every holder to refresh. A test is updated to new behaviour, never deleted to get green.
  A changed command updates its help page, and a new package gets a `docs/CODEMAP.md`
  line.
- **The open compatibility findings do not block 1.0** (*Decided 2026-11-29*, confirmed by
  Leon). They ship as the README's and the site's *Known limitations* and are fixed in
  1.x; each minor release in the plan below removes what it fixed from that list.

## At a glance (2026-11-30)

*`tests/test_roadmap_counts.py` checks this file's counts as well as v1's: each phase
heading's "N open" and this table must equal the `[ ]` items counted.*

| Section | Open | Next |
|---|---|---|
| Phase 1, trust | 13 | 1.10, what the 2026-12-04 bug hunt left open; 1.2 |
| Phase 2, teaching and analysis | 19 | 2.17, watch students on the Start page; then 2.1 and 2.2 |
| Phase 3, other people's MATLAB code | 19 | 3.19, what the course run left |
| Phase 4, Simulink for daily use | 25 | 4.0, Cedric inside subsystems; 4.1, the speed benchmark |
| Phase 5, plotting | 3 | 5.1, TeX text in labels |
| Phase 6, platform and distribution | 12 | 6.1, when SignPath answers |
| Phase 7, hardware, identification, symbolic | 5 | 7.1, `tfest`; then 7.3, `serialport` |
| Phase 8, scope bets | 3 | 8.4, code-first models, once 4.6 exists |

---

## Phase 1 — Trust: no wrong answers, no raw errors **13 open**

This phase never closes. It holds the known wrong results, the raw Python errors, the
places MATLAB's answer is still unchecked, and the tests that keep the docs honest. A
new wrong answer found anywhere is written here and taken before anything else.

The fixed places for finding bugs stay as decided in v1 (*Decided 2026-11-28*): the
edge probe (`tools/probe_edges.py`, run by `tests/golden/test_edge_probe.py` in the
normal suite, about 10 s),
and the help-page batches. No scheduled LLM agents that read code looking for bugs.

**Done when** (for each release): the probe reads 0 raw errors; every callable name has a
help page or is on the shrinking allowed list.

- [ ] **1.12 MIMO models need Slycot (bug loop round 2, 2026-12-12).** **L**
      python-control without Slycot cannot do MIMO `feedback`, `zero`/`zpkdata`,
      `step`/`impulse`/`initial`/`stepinfo` of a MIMO `tf`, `ss`/`minreal`/`tf2ss`/`norm`/`inv`
      of one, `margin`/`allmargin`/`bandwidth`/`pzmap`/`rlocus`, or `tfdata`/`ss2tf`/`errconst`
      of a MIMO `ss`. Round 2 turned every one of these leaks into one clean message
      ("This operation is not supported for MIMO models in Evans yet ...",
      `matlab_runtime.MIMO_MESSAGE`, tickets 109, 110, 138-140); the capability itself is
      the open work: either ship Slycot (a compiled dependency, hard on Windows) or write
      the MIMO paths ourselves (a transfer-function matrix to state space by minimal
      realisation, `zero` by the Rosenbrock matrix, the loop `feedback` as a matrix
      inverse). Also open from the same round: `plot(1:3,'foo')` (an invalid line
      specification) still draws; `containers.Map({'a','b'},{1,2}).ValueType` and the
      `KeyType` of `containers.Map(int32(1),5)` are Evans's guess (MathWorks' page does not
      say); a transfer function with a delay in `kalman` is refused for discrete models
      (use `lqe`).
- [ ] **1.2 `persistent` in the MATLAB Function block keeps no memory.** Checked
      2026-12-04: a model with `persistent n; n = n + u; y = n;` ran, and gave 3, 5, 7, ...
      for a constant `u = 1`, the same under RK45, RK23 and LSODA: the counter counts
      the solver's calls to the block (two per output sample here, plus the width
      probe), not steps. A silent wrong answer, so the block now refuses `persistent`
      when the model compiles ("persistent variables are not supported in a MATLAB
      Function block ...", `tests/golden/test_sim_library.py`). The real fix is still
      open: the translated function keeps its `persistent` store in the compiled
      function (`console/matlab.py` `_persist`), one per block, but nothing separates
      a trial evaluation from an accepted step. It needs the block to hold the
      committed state and a pending one, `Solver._output` (and the loop solver, and
      `linearize`) to evaluate against the pending copy, and a commit at each accepted
      step and at each discrete sample hit (as `fire` blocks do). Simulink itself
      updates persistents on minor steps too, so the useful case is a discrete sample
      time, which the block does not have yet (no `SampleTime` parameter). **M**
- [ ] **1.3 The edge probe's "left" list, checked against MATLAB.** Not crashes: places
      where MATLAB may answer and Evans refuses. Settle each from the
      documentation, then fix or write it on the help page. **S–M**
      Settled and locked by a test (2026-12-12; the documentation gives the answer, and
      Evans already agreed): vector `dim`, `'includenan'`, `mode(x, 'all')`,
      `cumsum(..., 'reverse')`, `nonzeros` of char (stays char), `linspace` with vector end
      points, `repmat` of a char with a row count. Still open:
      - Elementwise on char: `sqrt('a')`, `exp`, `sin`, `cos`, `sign`, `log`, `angle`
        (refused since 0.30.x); `char(NaN)`,
        `char(65+1i)`; `atan2` and `hypot` of char.
      - The size of `max(zeros(0,3))` and `min` of it (Evans: 0×0; MATLAB probably `1×0`
        or `1×3` empty; the documentation does not say).
      - `[1 0;0 0]\[1;1]`: Evans gives `[NaN; Inf]` from LU with the singular warning;
        check MATLAB's answer for an exactly singular system.
      - `logspace` with a complex end point.
- [ ] **1.4 Char matrices inside other functions.** Since 2026-12-12 `strvcat`, `[A; B]`,
      `[A, B]`, `cat`, `isequal`, `num2str` and `sprintf('%s', A)` take them. Still one-row
      only: `strtrim`, `regexprep`, `regexp`, `strfind`, `contains`, `strlength`, `sortrows`,
      `unique(A, 'rows')`, `ismember(..., 'rows')`, `reshape`, `string`, `mat2str`,
      `int2str`, `triu`; and `cellstr`, `strjust`, `validatestring` do not exist yet. **S–M**
- [ ] **1.8 Docs kept current by tests.** Every callable name has a help page or is on
      an allowed list that only shrinks (`docs/HELP_GAPS.md` ranks them); every module
      under `src/evans/` is named in `docs/CODEMAP.md`. At each release, read that
      release's diff against the docs it touches. **S**
- [ ] **1.9 Help pages for the 191 names left,** a batch of 15 a week, rank 2 (116
      course staples) before rank 3 (75 others). Sonnet writes each page and runs its
      example and edge cases against MATLAB's documentation; the bugs found go into
      this file at once. This is where the 0.30.5 to 0.30.7 bugs came from. **S each**

- [ ] **1.10 Possible wrong answers the 2026-12-04 bug hunt left open.** Each needs a
      look at MATLAB first, so none was changed. **S each**
      - `[n,d] = ss2tf([0 1;-2 -3],[0;1],[1 0],0)` gives `8.9e-16` where MATLAB prints a
        clean `0 0 1`; `place(A,B,[-1 -2])` for the poles A already has gives `4.4e-16 0`,
        MATLAB `0 0`; `norm(tf(1,[1 1]),inf) == 1` is false. Cause: `api.ss2tf` builds the
        numerator with `poly(A - b*C)` and does not round. A relative clean-up
        (entries below 1e-13 of the largest coefficient) would hide real tiny coefficients,
        so the rule needs MATLAB's own behaviour first.
      - `lsim` without a method always reads the input as a first-order hold; MATLAB's
        `'auto'` picks zero-order hold for an input that jumps. Evans needs MATLAB's test
        for "jumps" (the documentation does not give it).
      - `/`, `mod`, `idivide`, `bitshift` and comparisons of 64-bit integers beyond 2^53
        still go through double.
      - `mat2str('abc')` returns `'abc'` with single quotes (the 2026-11 tests assert it);
        the hunter says MATLAB writes `"abc"`. And `mat2str(single(pi))` now uses 7 digits
        (`3.141593`, the documented default); the hunter's `3.1415927` has 8.
- [ ] **1.13 Left over from bug loop round 3 (2026-12-12).** **S each**
      - `c(idx)` on a cell array with a matrix index still returns a row or column by the
        cell's own shape; `x(idx)` on numbers follows MathWorks' rule since ticket 201.
      - `'Variable'` `'p'` is only a printing change kept on the model (arithmetic loses
        it); `'q'` and `'z^-1'` are refused. A complex matrix mixing whole and fractional
        entries prints the whole ones bare (`1 + 2i   3.5000 - 1.0000i`).
      - Unverifiable from MathWorks' pages (tickets moved off): `tand(45)` exactly 1 (207),
        `isa(tf, 'DynamicSystem')` (227). `mat2str` was already right (208).
      - `Sample time: 0.1000 seconds` in a discrete model's display: MATLAB prints `0.1`;
        `tests/golden/test_sipro.py` asserts the four decimals, so it needs a MATLAB check.
- [ ] **1.14 Left over from bug loop round 5 (2026-12-12).** **S each**
      - `linearize('model')` and `linearize('model', 'R')` now say that Evans needs the
        input and output blocks; reading the analysis points from the model is not built
        (419; see 4.18 for MIMO).
      - Any library function that trips on an argument it has no use for (an empty array,
        a cell, a handle, a system) says `name: Invalid input arguments.` (433-435, 438,
        439). Each one wants its own MATLAB message; the generic one only hides Python's.
      - A 1x0 char array does not exist (`''` is the only empty char): `s(s=='z')` and
        `x(1:3)=[]` on a char give `''` (0x0), not 1x0 (411, 424).
      - `randi` draws with numpy, so `rng(0); randi(10)` is not MATLAB's 9; `rand` is now
        right (420).
      - Moved off for want of a MathWorks page: `sprintf`/`fprintf` with no data or an
        empty array (403), cell and struct display of `[1.5 2]` (401), a complex vector
        with a whole entry (402), `mat2str` of char (418, with 1.10).
- [ ] **1.11 Discretisation gap (2026-12-04).** **S**
      Model properties (names, MIMO `Numerator`/`Denominator`, `set(G, ...)` in place,
      `get(G)`), `format long` and the `damp` `Inf` were fixed on 2026-12-12.
      - `c2d(G, Ts, 'impulse')` is not supported; MATLAB's convention for the first
        sample (`g(0)`, is it halved?) is unverified, so none was guessed.
- [ ] **1.15 Discrete loops in Analyse (bug loop round 7, ticket 613).** **L**
      The Analyse loop (architecture, plots, metrics, design tools, presets) is continuous.
      A discrete model sent there is now refused with a message; before, it was shown with
      continuous stability and wrong plots. Full support needs z-plane stability, margins,
      root locus and time responses in every pane.

- [ ] **1.16 Fast relay switching runs slowly (bug loop round 10, ticket 1004).** **M**
      A relay with a small hysteresis round an integrator (band 3e-4, 10 s) takes about
      70 s; the result is right. Every switching restarts `solve_ivp`, about 4 to 8 ms of
      start-up and per-block Python overhead, and about 16000 switchings stay under the
      chattering limit. It needs a stepper that carries on across events (or a much
      cheaper model evaluation), checked against the results of today; goes with 4.1.
- [ ] **1.17 Building a large open model from the console is slow (ticket 1103).** **S**
      200 `add_block`/`add_line` pairs take about 36 s while the model is on the canvas:
      each command redraws and checks the whole diagram. Redraw once per event loop turn.

## Phase 2 — Teaching and the analysis workflow **19 open**

What a student in a control course does: enter a plant, see its responses, design a
controller against limits, and write it up. The first items remove the known
limitations a course meets (MIMO plots, time delays, the Lyapunov and Riccati
functions); then the Analyse workspace gets the design-by-limits tools and the live
panes v1 put off; last come the lab-report tools.

**Done when** a course's standard exercises (SISO and small MIMO, with delays) run in
Analyse and the console without a workaround, and a design can be tuned against its
limits by dragging on the panes.

- [ ] **2.17 Watch a few real students use the Start page** and note what they try
      first and where they get stuck. Cheap, and it should come before the larger
      Analyse items. **S**
- [ ] **2.1 MIMO `bode`, `nyquist` and `nichols`.** `bode(G)` of a 2×2 model stops
      with "plotting a MIMO model is not supported in Evans"; MATLAB draws an ny×nu
      grid of panels. The numbers already work (`[m, p, w] = bode(G, w)` is `ny×nu×N`).
      Needs a multi-panel figure, and system indexing (`G(1,2)` is "Indexing into a
      system is not supported" today), so one pair can be plotted too. On the README's
      *Known limitations*. **M**
- [ ] **2.2 Time delays on a model:** `'InputDelay'`, `'OutputDelay'` and `'IODelay'`
      on `tf`, `ss` and `zpk`. Today they stop with an
      error and the `tf` help page points at `pade`. Store the delay exactly, use it
      where it is exact (frequency response, `margin`, the step response by shifting)
      and say where a Padé approximation is used. On the *Known limitations*. **M–L**
- [ ] **2.3 Control and data functions the probe met:** `sigma` and `residue`, each
      with MATLAB's calling forms and a help page. (`lyap`, `care`, `dare` and the rest
      are done, 2026-12-23.) **S**
- [ ] **2.4 Limits tuning on a worker thread.** The search takes 3 to 4 s and freezes
      the window. **S**
- [ ] **2.5 Time-domain limits: undershoot, delay time and peak time.** Undershoot is a
      zone below 0 at the start of the step plot, for plants with an inverse response;
      delay time (50 %) and peak time are vertical zones. **S–M**
- [ ] **2.6 A peak control effort limit |u|.** The practical limit for actuator
      saturation. Needs the control signal on its own plot, or overlaid on the step
      pane. **M**
- [ ] **2.7 Frequency and disturbance limits.** Peak sensitivity Ms and peak of T,
      drawn as an M-contour on the Nichols view (reuse `mtune`); the largest output
      deviation after a load step; a noise-gain or bandwidth cap that keeps the
      derivative term sane. **M**
- [ ] **2.8 Nichols view controls.** Its own *M-circles* switch (the one on the Nyquist
      sub-tab already draws them on Nichols) and a K sweep that shifts the curve up and
      down, in `ui/tabs/frequency_tab.py`. **S–M**
- [ ] **2.9 The project keeps the analysis state:** snapshots and the ticked limits,
      as optional keys in `loop.json`. Additive, so no format version change. **S–M**
- [ ] **2.10 The Time and Frequency workflow panes update live;** their *Compute*
      buttons go. **S–M**
- [ ] **2.11 Design requirements on the panes.** Overshoot, settling time, damping and
      margins entered once in the Design tab and shaded on every pane they apply to.
      Shares the limit definitions with 2.5 to 2.7. **M–L**
- [ ] **2.12 Drag poles, zeros and gain on the pane grid's root locus and Bode,**
      replacing the small locus inside the Design tab. One undo step per drag, as the
      gain slider has. **L**
- [ ] **2.13 The script editor above the command window,** in one view, as an option
      next to today's separate tab. **M**
- [ ] **2.14 `publish` for plain `.m` files** to HTML and PDF, with the figures, for lab
      reports. **M**
- [ ] **2.15 `fit` with custom equations** (`fittype('a*exp(b*x)')`); refused today.
      **M**
- [ ] **2.16 A `cftool` curve-fitting window over `fit`.** After 2.15. **L**
- [ ] **2.18 Git status in the file browser** (a mark on changed and untracked files).
      Split from v1's "profiler, `publish`, git status" row. **S–M**
      *Decided by Leon 2026-11-30:* keep it (it had been proposed for closing).
- [ ] **2.19 A Learn tab: courses inside Evans** (*Leon's idea, 2026-12-26. Not to be
      started before the base is fixed: 1.0.1 and 1.0.2 first*). Lessons that teach the
      subject, not the program, in a live loop: "get the overshoot under 10 %", the
      student drags a pole, Evans checks it.
      - **First, one chapter:** 5 or 6 lessons of about 10 minutes, "Why does my loop
        oscillate?", from feedback to phase margin, tried on classmates. Go on only if
        they finish it and ask for more. Writing the lessons is the large part (all of
        classical and modern control is roughly 40 to 60), not the tab.
      - **Then** classical control, modern control, and perhaps other subjects. Each
        lesson can also be a web page and a reel.
      - **Courses download separately**, so they improve without an app update. A
        course is data: it can never run code by itself.
      - **A certificate of completion**, made on the student's PC with no account, and
        not called a university credit. A signed and numbered paper one by post for the
        first few who finish the whole course (the number depends on the cost); ask only
        them for an address, and delete it afterwards.
      - **All material is our own.** Nothing from a professor's slides or exercises, not
        even reworded.
      **L**

## Phase 3 — Running other people's MATLAB code **19 open**

Someone else's script should run, or stop with an error that names what is missing.
First the language gaps a large script hit (it is ordinary MATLAB
and Evans could not run it), then the missing names, then the data types in order of
how often course and lab code uses them. The last two items run Evans without a window,
for scripts and AI tools.

**Done when** that script runs inside Evans unchanged, and the
README's *Known limitations* no longer lists `eval`, `classdef`, `.mat` v7.3, tables or
sparse.

- [ ] **3.1 Caller frames:** `eval` that assigns inside a function, `evalin` and
      `assignin` with `'caller'`. Today `eval` in a function reads variables but cannot
      set them and `evalin` takes `'base'` only, because Evans has no caller frame it
      can write to. On the *Known limitations*. **M**
- [ ] **3.2 What large scripts still miss:** `setappdata`/`getappdata`,
      `onCleanup`, `zip`, `allchild`; `warning('off', id)`;
      `lastwarn` seeing the library's warnings, not only the script's; `getReport` with
      a stack (Evans keeps none yet). **M**
- [ ] **3.5 Tables and dates, the rest:** time zones, `stack`/`unstack`,
      `synchronize`, `fitlm` interactions, a datetime's two-line display, a time or row
      name as the subscript of a variable (`T.x(timerange(...))`). **L**
- [ ] **3.6 String arrays:** `missing` as a value (growing a string array already pads
      with a `<missing>` that only shows as such: `ismissing`, `strlength` giving `NaN`,
      and comparisons treat it as `""` for now) and `strings(n)`; string `.^` and `*`
      errors name only the operator. (Assigning into one, `unique`/set functions/`reshape`/
      `sortrows`/`strcat`/`sprintf` keeping the class, 2-D comparisons and `for` over a
      string array are done, bug loop round 4.) **S–M**
- [ ] **3.7 Integer types and `containers.Map`:** integer-valued Map keys (stored as
      doubles today), key types other than text and double, `copy`, Map arrays, integer
      N-D arrays. **S–M**
- [ ] **3.19 What the course run left** (21 MathWorks courses, 2026-12-23): `dictionary`,
      `functions`, the regression trees, `fitdist`, `stepwiselm`,
      `boxplot`, `ksdensity`, `pspectrum`, `polarplot`,
      `getframe`/`VideoWriter`, `imfilter` and its family. The whole list is
      `console/matlab_names.py`. Loops that fill a grid point by point run about 100 times
      slower than MATLAB's (a cavity-flow solver took minutes): see 3.20. **L**
- [ ] **3.20 Faster console loops.** Scripts that fill a grid point by point run about
      100 times slower than MATLAB's. In the course run of 2026-12-23, 23 of 262 files did
      not finish in 150 s, most of them fluid dynamics. Start with a benchmark made of
      such loops. **L** *Decided by Leon 2026-12-23:* part of 2.0.
- [ ] **3.8 N-D arrays in general.** Most functions outside the ones built for N-D see
      the `A(:,:)` view. List which ones course code uses, fix those first. **M**
- [ ] **3.9 `classdef`:** arrays of objects, `subsref`/`subsasgn`, property validation,
      `dynamicprops`, `@Class` folders, `import`. **L**
- [ ] **3.10 Sparse:** function handles as `A` in the iterative solvers;
      `lsqr`, `ilu`, `ichol`. **M**
- [ ] **3.11 `.mat` files hold every class, both ways.** Reading: tables, function
      handles and classes in a MATLAB-written v7.3 file are skipped with a warning.
      Writing: `save` skips function handles, tables, datetimes, durations, maps and
      LTI models with a warning per variable, and stops with "Cannot save variable"
      when one is named alone. In an ordinary (v7) file they are skipped with a
      warning too; reading tables, timetables and strings there comes first, since about
      30 data files of the course run hold them. **L**
- [ ] **3.12 `cellfun` and `arrayfun` with `'ErrorHandler'`;** refused today. **S**
- [ ] **3.13 `cd` lasts until changed,** as in MATLAB. Today it lasts one run; with a
      project open a console line starts in the project folder (R7). Check MATLAB's
      behaviour across scripts, then match it. **S**
- [ ] **3.14 `rng` gives MATLAB's streams,** so `rand` after `rng(0)` matches MATLAB
      It changes results, so the changelog lists it
      under *Changed* with the old and new values. **M**
- [ ] **3.15 `msgbox` returns at once,** as MATLAB's does; it waits until closed today.
      **S**
- [ ] **3.16 A profiler:** `profile on`, `profile off`, `profile viewer`. **M**
- [ ] **3.17 A command line:** `evans run script.m`, `evans eval "expr"`,
      `evans sim model.evx --stop T --out result.json`, with JSON output, exit codes
      and `--save-figs dir/` (PNG and PDF through `figure_mpl`). A console entry point
      in `pyproject.toml`, since the Windows exe is windowed. Find first which `lib_*`
      commands assume a window (the `close_figures`, `figure_open` and `simulink` hooks
      default to `None`). With its help page, tests, README counts and release notes,
      in one PR. **M**
- [ ] **3.18 A persistent session and an MCP server.** `evans serve` keeps one
      `Interpreter` behind a local socket or stdio loop, so numpy, scipy and control load
      once; an MCP server over it offers `eval`, `load_model`, `simulate`,
      `get_workspace` and `help`, with the help pages as tool docs. For working in the open window see 3.21. After 3.17. **L**
- [ ] **3.21 An AI agent in the open window.** People tell their own agent to do something
      in Evans and watch it happen: the agent works in the same console, workspace, model
      and plots as the user, over MCP, without the source code. Reuses the tools of 3.18,
      but runs them in the running app, on the GUI thread. Off by default, turned on in
      Preferences; reachable from this computer only, with a token; each new agent is
      approved once; the window shows while one is connected, with a button to stop it.
      Every change is a normal undo step, and a running script or simulation is never
      interrupted. First question: whether agents reach it by a small bridge program shipped
      with the app or directly. After 3.17; can come before 3.18. **L** *Decided by Leon
      2026-12-25:* in 1.3.

## Phase 4 — Simulink for daily use, speed first **25 open**

Evans runs the shipped examples 10 to 100 times slower than Simulink runs models of
that size (profiled 2026-11-27, 10 s simulated, RK45: `dc_motor` 0.30 s,
`cruise_control` 0.36 s, `inverted_pendulum` 0.56 s, `pid_saturation` 2.95 s). The
maths is not the cost: every block evaluation costs about 13 µs because each signal is
a 1-element numpy array (`np.atleast_1d` runs 650k times in one `pid_saturation` run,
`_Evaluator._inputs` in `sim/solver.py` allocates zeros on every call,
`PortRef.__hash__` runs 590k times, Saturation's nested `np.where` costs about 9 µs).
A Fcn block costs about 27 µs through the full interpreter and is about 60 % of the
pendulum's run. Each of the 2000 output points is a full diagram sweep. Cython alone
would not help. So speed comes first, then the clear errors, then what makes a model
reusable (subsystems), then the missing blocks and the editor.

**Done when** the shipped examples run in tens of milliseconds, a subsystem can be
reused from a file with its own parameters, and the scope does what a daily user
expects without exporting the data.

- [ ] **4.0 Cedric cannot see inside subsystems** (Leon, 2026-11-29): with the Model
      workspace inside a subsystem, asking Cedric about it directly gets an answer
      about the top level only. Cause: `ModelSource.describe` in
      `ui/assistant/sources.py` lists the root model's blocks and wires; a Subsystem's
      contents (its `model` parameter) are shortened by `_short` to a 60-character
      `repr`, and the source is never told which subsystem the canvas shows. Fix:
      describe the diagram the user is looking at first (its path, blocks, wires and
      its ports' names), then each subsystem recursively, indented and with a size
      cap, and say which level is on screen. Test: a model with a nested subsystem,
      the canvas inside it, and the context naming the inner blocks. **S**

**Speed**

- [ ] **4.1 A benchmark:** `tools/profile_sim.py` times each example and counts block
      evaluations, sweeps and solver restarts, so every speed change has a before and
      after. (`tools/sim_restarts.py` already logs restarts.) **S**
- [ ] **4.2 Quick wins in plain Python** (expect 2 to 4×). At compile time give every
      signal a slot in one flat float array and give each block plan the indices of its
      inputs; drop the repeated `atleast_1d`/`asarray` where the block contract already
      guarantees arrays; a float fast path in Sum, Gain, Saturation, PID, TransferFcn
      and Integrator. Results must not change: the sim golden tests and
      `test_model_compat.py` are the check. **S–M**
- [ ] **4.3 Accelerator mode** (expect 10 to 50×). Compile the flattened diagram into
      one generated function: linear blocks merged into `dx = A @ x + B @ u`, Fcn
      expressions translated to numpy once, the whole loop under Numba (a new
      dependency). Blocks that cannot be compiled fall back to today's
      path. A choice in the run settings until it matches normal mode on every test.
      Design pass on opus and its own session, after 4.2. **L**
      *Decided by Leon 2026-11-30:* Numba is allowed as a plain dependency, not an
      optional extra.

**Errors**

- [ ] **4.4 Retry a block parameter with its one obvious repair.** Seen 2026-11-18: a
      Repeating Sequence with `0, T_PWM/2, T_PWM` stopped the run with `CompileError
      ... (expected ')', found ',')`; `[0, T_PWM/2, T_PWM]` was meant. Start with
      vector parameters (`kind="vector"` in `sim/workspace.py`: a bare comma or space
      list gets brackets). Only a repair with a single reading that never changes a
      value; the run goes on and the bottom bar or tooltip says what changed; the
      corrected text is written back only if the user accepts. No clear fix: name the
      block and parameter, as now. Tests next to `test_sim_workspace.py`. **S–M**
- [ ] **4.5 `sim` given a model object returns the struct `sim('name')` returns.**
      Today it returns the Python result; the `sim` help page documents it and tests
      rely on `r.t` and `r.trace('G')`. Return the struct with those attributes kept on
      it, so nothing breaks. **S**
      *Decided by Leon 2026-11-30:* return the struct and keep `r.t` and `r.trace` on it.

**Subsystems.** Create from selection, expand, descend, nesting and conditional
subsystems exist (`sim/blocks/subsystem.py`, `compile.flatten`).

- [ ] **4.6 Masks:** a parameter dialog for a subsystem, with its own variables (`gain`,
      `Ts`) used by the blocks inside, an icon or text on the block, and a line of
      documentation. This is what makes a subsystem reusable. **M–L**
- [ ] **4.7 Subsystems from files, linked** (Leon's idea, 2026-11-11). *Insert ▸
      Subsystem from file…* brings in a subsystem built in its own `.evx`, read-only:
      it runs and can be opened. The first edit asks: *Modify in place* (cut loose, it
      becomes this model's own) or *Overwrite original `name.evx`* (every user picks it
      up). The link is saved by path, relative where possible, and the file's name shows
      on the block. This also replaces v1's "block libraries and linked blocks". **M–L**
      *Decided by Leon 2026-11-30:* the question is settled. Linked subsystems from `.evx`
      files are the one way to reuse a subsystem; v1's separate library format is not
      built. The library idea is kept in the Someday section.
      *Decided 2026-11-11:*
      - **Live link.** A change to the source reaches every model that uses it when
        that model next opens.
      - **Warn when editing a source.** Opening the source and changing it says "This
        model is a subsystem in `name.evx`, `name2.evx`, … Are you sure?". Evans keeps
        an index of links in app data, written whenever a model with links is saved,
        and says "used by models Evans has seen" when the list may be incomplete.
      - **Missing source.** The block shows a large "Subsystem source missing" error
        and the model refuses to run; its properties give the last full path and the
        file name, so it can be found or relinked.
- [ ] **4.8 Referenced models** (a Model block): run another `.evx` as a block, with
      its own run settings and a normal or accelerated choice. Build with 4.7 in mind.
      **L**
- [ ] **4.9 Port handling:** port names from the Inport and Outport blocks, shown on
      the block; reordering; wires kept when a port is added or removed. **S–M**
- [ ] **4.10 Wire names survive a subsystem edit** (renaming or moving a block inside).
      They already pass through flattening (2026-11-09). **S**
- [ ] **4.11 Atomic subsystems** and a subsystem-level sample time, which Evans
      flattens away today. **M**
- [ ] **4.12 Variant subsystems and function-call subsystems.** **M each**

**Blocks**

- [ ] **4.13 Two small block gaps:** Memory inherits its sample time, as Simulink's
      does (today it must be stated); a Counter Free-Running beside Counter Limited.
      **S**
- [ ] **4.14 Data stores with several writers,** so a read feeding its own write is no
      longer reported as an algebraic loop. **M**
- [ ] **4.15 Enabled-and-triggered subsystems** (more than one control port). **M**
- [ ] **4.16 Buses.** Cut on purpose until Goto/From existed, which it does; nobody
      has decided since. **M**
      *Decided by Leon 2026-11-30:* build virtual buses (Bus Creator and Bus Selector, no
      bus objects), after masks (4.6).
- [ ] **4.17 A graph editor for Signal Builder;** it takes typed points today. **M**
- [ ] **4.18 MIMO `linearize`.** **M**
- [ ] **4.19 Live parameter sliders during a run.** **M**
- [ ] **4.20 A user block API,** the S-function equivalent. **M**
      *Decided by Leon 2026-11-30:* its form is the user block API beside toolboxes on
      the path (see 8.7).

**Editor and scope**

- [ ] **4.21 Automatic layout that is good** (Leon, 2026-11-18: block placement is one
      of Simulink users' biggest complaints, so this is a reason to pick Evans). Today:
      Fit, Align and Space (`ui/sim/arrange.py`) and a router (`route` in
      `ui/sim/items.py`). Wanted: *Arrange model* as one undo step (flow left to right,
      the forward path straight, feedback below and back, sources left, sinks right,
      few crossings and bends, aligned ports, room for labels; a layered layout with
      feedback edges reversed is the likely start); *Arrange selection*; gentle
      placement of a new block next to what it connects to; a layout for models built
      without positions (`add_block`, an import); per-level layout of subsystems. Never
      move a pinned or placed block unless asked. Tests: no overlaps, no more crossings
      than a hand-drawn reference on the examples and course models, and arranging
      twice changes nothing. Design pass on opus; touches `sim/model.py`,
      `ui/sim/canvas.py` and the router. **L**
- [ ] **4.22 Scope scaling** (`ui/sim/scope.py`): manual and auto limits, per-channel
      offset and scale, log axes, linked time axes across scopes, zoom to a box, *Fit*
      and *Reset*. **M**
- [ ] **4.23 Scope look and readouts:** line width, colour and style per channel,
      markers, legend position, grid and title, saved in the model; cursors with a delta
      between two; min, max, mean and peak-to-peak over a range. **M**
- [ ] **4.24 Scope to console:** send the plotted channels to the workspace as a
      `timeseries` or struct, and *Open as figure* to go on with plot commands. **S–M**

## Phase 5 — Plotting **3 open**

Plots are where a lab report is judged, so labels must come out as MATLAB draws them.
2-D figures are drawn by pyqtgraph (`ui/console/figure_view.py`); 3-D, pies, PDF and EPS
by matplotlib (`console/figure_mpl.py`).

**Done when** a course's plotting script, labels and legends included, gives the same
figure as MATLAB.

- [ ] **5.1 TeX text in labels.** MATLAB's default interpreter is `'tex'`, so
      `ylabel('\alpha (rad)')` shows α and `legend('\alpha_c')` a subscript. Evans
      prints the string as typed, in saved figures (`figure_mpl.py`: titles, labels,
      legend, `_Painter._text`) and probably on screen (not yet checked). One TeX
      subset to mathtext translator (`\alpha`…, `_x`, `^x`, `\it`, `\bf`) shared by both
      paths, and the `'Interpreter'` option (`'tex'`, `'latex'`, `'none'`). Found
      2026-11-24 by the lab-report session. **M**
- [ ] **5.2 `legend` honours every `'Location'`,** not only the four corners. **S**
- [ ] **5.3 `[az, el] = view` reads back the angle** the mouse set on 3-D axes. **S**

## Phase 6 — Platform and distribution **12 open**

Getting Evans onto machines and keeping work safe on them. Most items here wait on
something outside the code.

*Decided 2026-11-11 (do not reopen):* Windows code signing is free only (the SignPath
Foundation; if they decline, Evans stays unsigned and the install page explains
SmartScreen); paid Certum signing and Apple notarisation ($99 a year) only once Evans
has real users; no Intel Mac build unless someone asks; a Linux build is not for 1.0,
maybe 2.0, and 1.x runs from source on Linux; `.fmdl` reading is guaranteed for all of
1.x.

**Done when** the Windows installer is signed or the reason it is not is on the install
page, Linux users have a package, and a crash loses no more than the last few seconds
of work.

- [ ] **6.1 Windows signing through the SignPath Foundation.** Leon applies (the
      all-rights-reserved licence may be an obstacle); if accepted, wire it into CI.
      **S–M**
- [ ] **6.2 Recovery leftovers** (`ui/recovery.py`): it does not cover the workspace (a
      `save` of it can be large, and not every value can be written yet, see 3.11),
      copies only on the timer and not on an edit pause, and its dialog cannot restore
      the older model copies it keeps. **M**
- [ ] **6.3 A Linux build** (AppImage or `.deb`). CI already tests on Ubuntu. **M**
- [ ] **6.4 macOS notarisation,** and an Intel build if anyone asks. Held until Evans
      has real users (it is paid). **M**
- [ ] **6.5 Mac self-update:** a helper that waits for Evans to quit, swaps the `.app`
      and relaunches, then the `.dmg` checksum check. Needs 6.4 first (Gatekeeper
      quarantines a replacement signed ad hoc). Until then the Mac offers the download
      page. **M**
- [ ] **6.6 Check 150 % display scaling on a real screen** (windows, panes, icons, the
      side panels at 150 %). Deferred by Leon on 2026-11-29 from R9 to after 1.0. **S**

- [ ] **6.7 An architecture page on the site** (Leon, 2026-11-30). A tab on the site with an
      interactive diagram of how Evans is built: the console and its MATLAB runtime, the
      simulator, the analysis core and the Qt layer, and how they talk. Made with
      [Archify](https://github.com/tt-a1i/archify) (an agent skill, Apache-2.0) or
      something like it, after 1.0. **S–M**
      - *Kept true:* built from `docs/CODEMAP.md`, and a test checks that every package and
        module the diagram names exists (as `tests/test_codemap.py` does for the code map),
        so it fails rather than going stale.
      - *Looks like the site:* the site's own design and accent colours, through the tool's
        themes or by restyling its output; if that is awkward, a hand-drawn interactive SVG.
      - *Installing the tool:* its README installs it by having an agent follow an
        `llms.txt` from the web. Read what it installs first, and Leon approves it before it
        is added.

- [ ] **6.9 "Run in Evans" on the site's examples** (*Decided* by Leon 2026-12-08). A
      button beside Copy that opens the example in Evans's console through an `evans://`
      link the installed app registers (Windows registry, macOS `CFBundleURLTypes`),
      falling back to Copy when nothing answers. The app side needs care: a link from any
      web page must never run code unasked, so Evans shows the code and waits for Enter.
      **M**

- [ ] **6.11 Tour screenshots taken by the app** (*Decided* by Leon 2026-12-08). A tool
      starts Evans offscreen, opens each Tour scene and saves it in both themes, so the
      pictures never fall behind the UI. **M**
      - *The real work:* a scripted way to put the app into each scene (open a pane,
        load an example, run a step); the saving is easy once that exists.
- [ ] **6.12 Gallery of the example models** (*Decided* by Leon 2026-12-08). One card per
      File > Examples model, with its diagram drawn the way the block drawings are and its
      scope output. **M**
      - *Build:* the outputs come from running each model at build time; like the block
        drawings, the pictures are committed, since the Pages CI has no Qt.
- [ ] **6.13 Data tips on the example plots** (*Decided* by Leon 2026-12-08). Hover or tap
      a line to read the value under it, from the data the build already has. **S–M**
      - *How:* the build writes each plot's line points beside its SVG; a small script
        maps the cursor to the nearest point.
- [ ] **6.14 Full function reference** (*Decided* by Leon 2026-12-08). A page built from
      the help pages (`src/evans/help/pages/*.md`), grouped and filterable like Commands,
      and searched by Pagefind. **M**
      - *Risk:* 626 pages make one long page; it may need one page per group.

## Phase 7 — Hardware, identification, symbolic **5 open**

The Arduino, motor and drone users, and small-firm control work: measure a plant, fit a
model, tune a controller. Not started. *Decided by Leon 2026-11-30:* `tfest` and
`serialport` first (7.1, 7.3), the rest later; the order inside the phase is from
measured data towards hardware in the loop.

**Done when** a step test logged over a serial port can be turned into a model with
`tfest` and tuned with `pidtune` without leaving Evans.

- [ ] **7.1 `tfest` from step and frequency data** by least squares, with `iddata` and
      `compare`, feeding `pidtune`. **M**
- [ ] **7.2 The rest of identification:** `arx`, `ssest`, `procest`. **L**
- [ ] **7.3 `serialport`,** `readline`, `write`, `flush`, `configureTerminator` over
      pyserial (a new dependency, allowed as a plain dependency, not an optional extra;
      *Decided by Leon 2026-11-30*), with a live-plot recipe. **S–M**
- [ ] **7.4 Serial in and out blocks for the Model tab,** and a run paced to real time.
      **L**
- [ ] **7.5 Symbolic:** symbolic functions (`syms y(t)`) and `dsolve`, `ztrans`/
      `iztrans`. Also symbolic arrays of more
      than two dimensions. Symbolic functions are the hard part, and in the course run of
      2026-12-23 they stopped more sections than anything else Evans could have. **M**
      *Decided by Leon 2026-12-23:* a focus of 2.0.

## Phase 8 — Scope bets, decided **3 open**

Each of these is a project of its own. Leon decided the scope questions on 2026-11-30:
the three below stay in v2, and the other four moved to the Someday section.

**Done when** each of the three is built as decided.

- [ ] **8.3 `.slx`/`.mdl` import,** so a colleague's model opens. PreLoadFcn and InitFcn
      callbacks that only call scripts map onto model scripts. **L**
      *Decided by Leon 2026-11-30:* in a perfect world, import everything Evans can
      represent. A block Evans lacks comes in as a clearly marked unsupported placeholder
      that keeps its position, ports and wires, and a report lists what was not
      converted.
- [ ] **8.4 Code-first models,** built in code and round-tripping with the canvas. **M–L**
      *Decided by Leon 2026-11-30:* build on the MATLAB-style `add_block`, `add_line` and
      `set_param` the console already has; no separate Python `Model()` API.
- [ ] **8.7 An extension mechanism:** user toolboxes on the path (as `addpath` allows)
      plus the user block API (4.20), and a place to share them. **L**
      *Decided by Leon 2026-11-30:* the toolboxes on the path, the user block API, and a
      place to share them.

---

## Release plan

No dates. A minor release is cut when its group is done; Phase 1 fixes go out as patch
releases (1.0.x) whenever there is one worth shipping. Each minor release removes what
it fixed from the README's *Known limitations* and adds its section to `CHANGELOG.md`
and the site's patch notes.

- **1.1, fewer known limitations.** Items 1.1 to 1.6 (the wrong results and the probe's
  list), 2.17, 2.1 (MIMO plots), 2.2 (time delays), 2.3 (Lyapunov, Riccati and the rest),
  2.4, 5.1 (TeX labels), 5.2. Afterwards the *Known limitations*
  list should hold only the language gaps of Phase 3.
- **1.2, Simulink speed and clearer errors.** Items 4.1, 4.2, 4.4, 4.5, 4.9, 4.10, 4.13, and
  the scope items 4.22 to 4.24.
- **1.3, other people's code, and Evans without a window.** Items 3.1, 3.2, 3.6, 3.7,
  3.12 to 3.15, the command line 3.17, and an AI agent in the open window 3.21.
- **1.4, the analysis workflow.** Items 2.5 to 2.10, 2.13, 2.14, 2.15.
- **1.5, models that grow.** Items 4.6, 4.7, 4.11, 4.14, 4.15, 4.21, and 4.16 (buses, decided).
- **1.6 and later**, one large item per release, in roughly this order: 2.11 and 2.12 (requirements and dragging on the panes), 3.11 (`.mat`
  for every class), 3.5 and 3.8, 3.9 (`classdef`), 3.10, 4.8,
  4.12, 4.17 to 4.20, 2.16, 3.16, 3.18, then Phase 7 (7.1 and 7.3 first) and Phase 8.
  Phase 6 items ship when what they wait for happens (SignPath's answer, real users).
  2.19 (the Learn tab) has no release yet: its first chapter is the candidate for the main
  feature of 1.1, once Leon says the base is ready.

- **2.0, speed and symbolic functions** (*decided by Leon 2026-12-23*). Items 3.20 (console
  loops), 4.3 (the simulator's accelerator) and 7.5 (symbolic functions, `dsolve`). The
  benchmark and the quick wins (4.1, 4.2) stay in 1.2, as the groundwork.

**What 2.0 may also break.** 2.0 is the only release that may make a change the
stability policy forbids in 1.x: several together, announced in the changelog's *Changed* section one minor release
before. The likely ones:

- A model-file change older readers cannot handle (for example if buses, masks or
  referenced models cannot be added as optional fields), or dropping `.fmdl` from Save
  As.
- Removing a command from the help index, or changing an argument order or a
  documented on-purpose difference from MATLAB (such as 4.5, had it returned a struct
  without the Python attributes).
- Making the Python API (`evans.*`) part of the promise, which would need it documented
  and frozen.
- A settings rework that cannot migrate old keys.

A fix that brings an answer in line with MATLAB is not a breaking change (policy rule 2):
`rng` streams (3.14) and `cd` lasting (3.13)
ship in 1.x under *Changed*. The Linux build is a milestone that could be named 2.0, but
it breaks nothing and need not wait for one.

---

## Someday: good ideas not planned for v1 or v2

These are cool ideas that do not need to be in v1 or v2. Nothing here is scheduled, and
none of it is an open item in the counts. An item moves into a phase when someone needs it.

- **Physical (acausal) modelling** (was 8.1), the one large gap that keeps the Model tab
  from replacing Simulink at work. Leon: "I love the idea, but not in v1.x." **L**
- **FMU import and export** (was 8.2; FMI 2 and 3), so Modelica plants can run on the
  canvas. If it is ever built, fmpy is allowed as a plain dependency (*Decided by Leon
  2026-11-30*). **L**
- **A browser build** (was 8.5) through Pyodide: the Qt-free core in a web page, nothing
  to install. The core stays Qt-free so the door stays open. **L**
- **Stateflow-like state machines, code generation, MPC, H∞/μ, an App Designer
  equivalent** (was 8.6). **L each**
- **A library format** (Simulink-style block libraries shown in the palette). Added
  2026-11-30; linked `.evx` files (4.7) are the way to reuse a subsystem until then.

---

## Questions for Leon

Leon answered all twelve on 2026-11-30. There are no open questions left.

**Answered by Leon, 2026-11-30**

1. **Physical (acausal) modelling (8.1).** "I love the idea, but not in v1.x." Moved to
   the Someday section.
2. **FMU import and export (8.2).** Leon asked for a section for things that are cool
   but do not need to be in v1 or v2; 8.2 moved to Someday.
3. **`.slx`/`.mdl` import (8.3).** Stays. The goal is to import everything Evans can
   represent; blocks it lacks come in as marked placeholders, with a report.
4. **Code-first models (8.4).** (b) Build on `add_block`, `add_line` and `set_param`; no
   Python `Model()` API.
5. **A browser build (8.5).** Moved to Someday.
6. **Stateflow, code generation, MPC, H∞/μ, App Designer (8.6).** Moved to Someday.
7. **An extension mechanism (8.7, and the form of 4.20).** (b) Toolboxes on the path plus
   the user block API, and a place to share them.
8. **Phase 7 scope.** (b) `tfest` and `serialport` first (7.1, 7.3), the rest later.
9. **Buses (4.16).** (a) Build virtual buses, after masks (4.6).
10. **Libraries or subsystems from files (4.7).** Linked subsystems from `.evx` files
    only; v1's library format is not built, and the idea is noted in Someday.
11. **`sim` given a model object (4.5).** (a) Return the struct, keep `r.t` and
    `r.trace` on it.
12. **New dependencies** (Numba for 4.3, pyserial for 7.3, fmpy if FMU is ever built).
    (b) Allowed as plain dependencies, not optional extras.

Also decided: the active-pane marker (v1 row 85) is closed; git status in the file
browser is kept (2.18).

---

## Appendix: the v1 to v2 map

Every open `[ ]` item in v1 (`docs/ROADMAP.md` on 2026-11-29), one row each, in v1's
order. v1 had **98** such lines, plus the one Phase 4 item added on 2026-11-29 by the
edge-probe batch, so **99 rows**; row 100 is the Cedric item added later that day, which
this file already carried as 4.0. Nested items (the seven limits-tuning parts) are rows
of their own, as the count includes them. Checked again on 2026-11-29 before v1 was
trimmed: 100 open lines in v1, 100 rows here.

Summary: 95 rows land in v2 (four of them in the Someday section); 3 are done at 1.0 (the
1.0 section's two items and R9); 1 was closed by Leon on 2026-11-30 (the active-pane
marker, row 85, noted in `docs/HISTORY.md`). Git status in the file browser, a part of
row 74, was kept as 2.18.

| # | v1 item | v1 section | v2 | Note |
|---|---|---|---|---|
| 1 | `docs/ROADMAPv2.md` from scratch | 1.0 | done at 1.0 | this file |
| 2 | Tag 1.0 | 1.0 | done at 1.0 | |
| 3 | `nextpow2` | Phase 1 | done | 2026-12-23 |
| 4 | `cftool` GUI | Phase 1 | 2.16 | |
| 5 | `fit` with custom equations | Phase 1 | 2.15 | |
| 6 | `cellfun`/`arrayfun` `'ErrorHandler'` | Phase 1 | 3.12 | |
| 7 | `rng` streams not MATLAB's | Phase 1 | 3.14 | |
| 8 | `cd` lasts one run | Phase 1 | 3.13 | |
| 9 | Buses | Phase 2, engine | 4.16 | decided 2026-11-30: build virtual buses |
| 10 | `sim` of a model object returns Python result | Phase 2, engine | 4.5 | decided 2026-11-30: return the struct |
| 11 | MIMO `linearize` | Phase 2, engine | 4.18 | |
| 12 | Live parameter sliders | Phase 2, engine | 4.19 | |
| 13 | User block API (S-function) | Phase 2, engine | 4.20 | decided 2026-11-30: user block API plus toolboxes |
| 14 | Fcn block `persistent` has no memory | Phase 2, engine | 1.2 | moved up: may be a silent wrong answer |
| 15 | Memory needs its sample time | Phase 2, engine | 4.13 | merged with Counter |
| 16 | Signal Builder typed points | Phase 2, engine | 4.17 | |
| 17 | Counter Limited only | Phase 2, engine | 4.13 | merged with Memory |
| 18 | Data stores, one writer | Phase 2, engine | 4.14 | |
| 19 | One control port per conditional subsystem | Phase 2, engine | 4.15 | |
| 20 | Retry with the obvious fix | Phase 2, engine | 4.4 | |
| 21 | Speed benchmark | Phase 2, speed | 4.1 | |
| 22 | Quick wins in plain Python | Phase 2, speed | 4.2 | |
| 23 | Accelerator mode | Phase 2, speed | 4.3 | Numba allowed as a plain dependency (2026-11-30) |
| 24 | Masks | Phase 2, subsystems | 4.6 | |
| 25 | Block libraries and linked blocks | Phase 2, subsystems | 4.7 | merged with insert-from-`.evx`; decided 2026-11-30: linked `.evx` only, library format to Someday |
| 26 | Referenced models | Phase 2, subsystems | 4.8 | |
| 27 | Insert subsystem from `.evx` | Phase 2, subsystems | 4.7 | Decided notes kept |
| 28 | Atomic subsystems, subsystem sample time | Phase 2, subsystems | 4.11 | |
| 29 | Variant and function-call subsystems | Phase 2, subsystems | 4.12 | |
| 30 | Port handling | Phase 2, subsystems | 4.9 | |
| 31 | Stable signal names across a subsystem edit | Phase 2, subsystems | 4.10 | |
| 32 | Automatic block layout | Phase 2, editor | 4.21 | |
| 33 | Scope scaling | Phase 2, editor | 4.22 | |
| 34 | Scope look and readouts | Phase 2, editor | 4.23 | |
| 35 | Scope hand-off to the console | Phase 2, editor | 4.24 | |
| 36 | Handle graphics | Phase 3 | done | 2026-12-23 |
| 37 | `imread` | Phase 3 | done | 2026-12-23 |
| 38 | Nichols K sweep and M-circles | Phase 3 | 2.8 | the already-drawn M-contours noted; teaching, not plotting |
| 39 | `[az, el] = view` readback | Phase 3 | 5.3 | |
| 40 | `legend` `'Location'` corners only | Phase 3 | 5.2 | |
| 41 | TeX text in labels | Phase 3 | 5.1 | the 2026-11-26 hold has lapsed |
| 42 | `eval`/`evalin` in functions | Phase 4 | 3.1 | merged with the caller-frame part |
| 43 | Integer types (Map keys, N-D) | Phase 4 | 3.7 | merged with `containers.Map` |
| 44 | `containers.Map` gaps | Phase 4 | 3.7 | merged with integer types |
| 45 | Tables and dates | Phase 4 | 3.5 | `categorical` done 2026-12-23 |
| 46 | String arrays | Phase 4 | 3.6 | |
| 47 | N-D arrays | Phase 4 | 3.8 | sharpened: course functions first |
| 48 | `classdef` | Phase 4 | 3.9 | |
| 49 | Sparse | Phase 4 | 3.10 | |
| 50 | `.mat` v7.3 reading tables, handles, classes | Phase 4 | 3.11 | merged with `save` writing every class |
| 51 | Open Evans's `.mat` v7.3 and `.mlx` in MATLAB | Phase 4 | open | |
| 52 | `msgbox` waits until closed | Phase 4 | 3.15 | |
| 53 | MIMO `bode`, `nyquist`, `nichols` | Phase 4 | 2.1 | teaching first; adds system indexing |
| 54 | Control and data functions the probe met (added 2026-11-29) | Phase 4 | 2.3 | |
| 55 | `serialport` | Phase 5 | 7.3 | |
| 56 | System identification | Phase 5 | 7.1, 7.2 | split: `tfest` (M), the rest (L) |
| 57 | Symbolic (`dsolve`, `ztrans`, `fourier`) | Phase 5 | 7.5 | |
| 58 | Simulink hardware blocks, real-time pacing | Phase 5 | 7.4 | |
| 59 | Linux build | Phase 6, distribution | 6.3 | |
| 60 | macOS notarisation, Intel build | Phase 6, distribution | 6.4 | held until real users |
| 61 | Windows signing through SignPath | Phase 6, distribution | 6.1 | |
| 62 | Mac self-update | Phase 6, distribution | 6.5 | |
| 63 | Fix what the edge probe finds | Phase 6, bug finding | 1.1, 1.3, 2.3 | steps 1 to 4 done; the "left" list split by kind; the release check is in the suite |
| 64 | Docs kept current by tests | Phase 6, bug finding | 1.8 | |
| 65 | Help-page batches, one a week | Phase 6, bug finding | 1.9 | merged with help coverage (row 73) |
| 66 | Recovery leftovers | Phase 6, autosave | 6.2 | |
| 67 | Withdrawn 2026-12-26 | Phase 6 | | |
| 68 | 3 cases where Evans errors | Phase 6 | 2.2 | `categorical` done 2026-12-23, the delays to 2.2 |
| 69 | N-D cells and empties | Phase 6 | 1.1, 1.5 | the two wrong sizes to 1.1, the refusals to 1.5 |
| 70 | `save` writes only some classes | Phase 6 | 3.11 | merged with `.mat` v7.3 reading |
| 71 | Char matrices, what is left | Phase 6 | 1.4 | `strvcat` kept with it |
| 72 | Script gaps | Phase 6 | 3.2, 3.1 | caller frames to 3.1, the rest to 3.2 |
| 73 | Help pages for the remaining names | Phase 6, help | 1.9 | merged with row 65; one list, 191 names |
| 74 | Profiler, `publish`, git status | Phase 6, tools | 3.16, 2.14, 2.18 | split; git status in the file browser kept as 2.18 (Leon, 2026-11-30) |
| 75 | `B905` audit | Phase 6, tools | 1.6 | |
| 76 | Physical (acausal) modelling | Phase 7 | Someday (was 8.1) | decided 2026-11-30 |
| 77 | FMU import/export | Phase 7 | Someday (was 8.2) | decided 2026-11-30 |
| 78 | `.slx`/`.mdl` import | Phase 7 | 8.3 | decided 2026-11-30: import everything representable |
| 79 | Code-first models | Phase 7 | 8.4 | decided 2026-11-30: `add_block` route |
| 80 | Browser build | Phase 7 | Someday (was 8.5) | decided 2026-11-30 |
| 81 | Stateflow, codegen, MPC, H∞/μ, App Designer | Phase 7 | Someday (was 8.6) | decided 2026-11-30 |
| 82 | Extension mechanism | Phase 7 | 8.7 | decided 2026-11-30: toolboxes, block API, sharing |
| 83 | R9, hardening, documentation, release | Phase 8 | done at 1.0 | its "left for Leon" parts are the road to the tag |
| 84 | Command line for scripts and AI tools | Phase 8.4 | 3.17, 3.18, 3.21 | split: CLI with docs (M), serve and MCP (L), an agent in the open window (L, added 2026-12-25) |
| 85 | Visual marker for the active pane | Phase 8.4 | closed (2026-11-30, Leon) | *Decided 2026-11-23: not now*, with no trigger set; reopen if someone asks which pane a command went to |
| 86 | Drag poles, zeros, gain on the panes | Phase 8.4 | 2.12 | |
| 87 | Design requirements as shaded regions | Phase 8.4 | 2.11 | |
| 88 | Script editor above the command window | Phase 8.4 | 2.13 | |
| 89 | Live Time and Frequency panes | Phase 8.4 | 2.10 | |
| 90 | Snapshots saved in the project | Phase 8.4 | 2.9 | merged with the ticked limits (row 99) |
| 91 | Start page check with real students | Phase 8.4 | 2.17 | moved to the front of Phase 2 |
| 92 | Limits tuning follow-ups (the parent) | Phase 8.4 | 2.4 to 2.7, 2.9 | the parts below are its contents |
| 93 | Undershoot limit | Phase 8.4, limits | 2.5 | merged with delay and peak time |
| 94 | Peak control effort limit | Phase 8.4, limits | 2.6 | |
| 95 | Delay time and peak time limits | Phase 8.4, limits | 2.5 | merged with undershoot |
| 96 | Ms and peak of T limits | Phase 8.4, limits | 2.7 | merged with disturbance and noise |
| 97 | Disturbance rejection, noise-gain cap | Phase 8.4, limits | 2.7 | merged with Ms |
| 98 | Limits search on a worker thread | Phase 8.4, limits | 2.4 | |
| 99 | Remember the ticked limits in the project | Phase 8.4, limits | 2.9 | merged with snapshots |
| 100 | Cedric cannot see inside subsystems (added 2026-11-29, before the v1 trim) | Phase 2, engine | 4.0 | already in this file as 4.0 when v1 was trimmed |
