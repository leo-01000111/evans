# Evans history

What was built, in order, with the decisions taken on the way and why, the numbers
that were measured, and the limits that were accepted. **Open work is not here:** it is
in `docs/ROADMAP.md`, the only place an open item lives. When a roadmap item is done,
its text and notes move to the end of the matching part below.

This file replaced five planning documents on 2026-11-19: the v1 spec
(`docs/PLAN-v1-classical-spec.md`), the v2 plan (`docs/PLAN.md`), the UI redesign plan
(`docs/UI-PLAN.md`), the 1.0 proposal (`docs/1.0-PROPOSAL.md`) and the finished half of
`docs/ROADMAP.md`. Their full text is in git history before that date. Paths and line
numbers in the older parts describe the code as it was then.

1. The v1 spec (September 2026)
2. The v2 plan, phases 1 to 8 (October 2026)
3. The UI redesign, UI-1 to UI-8 (October 2026)
4. The roadmap's finished work, Phases 0 to 6 (from 2026-10-27)
5. The 1.0 proposal (2026-11-11)
6. Phase 8, the interface rework: the audit and the finished packages (from 2026-11-16)

---

## 1. The v1 spec (September 2026)

The first goal: a native desktop tool for the CLACO "Classical Control" course, built on
python-control, scipy, numpy and sympy, with PySide6 and pyqtgraph for the window. The v2
plan (part 2) found it about 90 % implemented and replaced it.

### Architecture (fixed diagram, not free-form)
The block diagram is the course's "chosen architecture" (ch5 slide 16/24):

```
                                  di            do
                                   |             |
 r --> [K1] --> (+)--> e --> [K2] --> u --(+)--> [G] --(+)--> y
                 ^(-)                                          |
                 |                        n --(+)--------------+
                 +---------------------------------------------+
```
Blocks: K1 (feedforward, default 1), K2 (feedback controller), G (plant). Optional sensor H in
the return path (default 1). Signals: inputs r, di, do, n; outputs y, u, e.
Notation from the course: L = K2·G (loop), S = 1/(1+L), T = L/(1+L).
All 8 closed-loop TFs (r,di,do,n → y,u) are derived from these; user picks any (input, output)
pair as the "signal tap" to analyse. Also analyse open-loop G, L, S, T directly.

### Layout
Left panel: SVG-like block diagram drawn with Qt (QGraphicsScene). Click a block → editor panel
below; click a signal label → sets analysis tap. Right panel: tabs.

Block editor — TF input modes: polynomial coefficients; expression string
`(s+1)/(s^2+0.5s+1)` (sympy parse); ZPK; 1st-order preset (K, tau); 2nd-order preset (K, zeta, wn);
pure delay approximation (Pade). Always show the factored/normalised form.

#### Tabs
1. **System** — factored TF, poles/zeros table (Re, Im, zeta, wn, tau), stability verdict,
   minimum-phase check, DC gain, system type.
2. **Time** — step / impulse / ramp for the chosen tap, amplitude & initial value; metrics
   (Mp %, tp, ts at ±2% and ±5%, tr 10–90% and 0–100%, undershoot Mu, y_inf) with markers and
   the ±delta band drawn on the plot. **Parameter sweep overlay**: pick any block parameter
   (e.g. Kp) and a list/range of values → overlaid curves with legend (generalises the old
   "multi-K graph").
3. **Frequency** — Bode (mag dB + phase) with GM, PM, w_c (gain crossover), w_180, -3 dB
   bandwidth, resonant peak Mr marked. Nyquist with -1 point, unit circle, M-circles, modulus
   margin circle. Nichols. Overlay L, S, T. Delay margin printed.
4. **Stability** — Routh table (sympy; with a symbolic K → range of stabilising K), closed-loop
   pole map, Nyquist encirclement count (P, N, Z), root locus vs K.
5. **Performance** — system type, steady-state error for step / ramp / parabola, static error
   constants Kp Kv Ka, disturbance and noise rejection (|S|, |T|), bandwidth, trade-off notes.
6. **Design** — controller structure picker for K2: P / PI / PD / PID (ideal & filtered
   derivative) / lead / lag / lead-lag / custom TF. Live sliders for every parameter → all open
   plots refresh. Ziegler–Nichols buttons (step-response method and ultimate-gain method),
   pinned "snapshots" for before/after comparison.

Extras: save/load session (JSON), export plot PNG, copy MATLAB-style text report, a menu of
presets (1st order, 2nd order under/critically/over-damped, integrator + lag, unstable plant,
non-minimum-phase zero, satellite double integrator from ch2).

---

## 2. The v2 plan, phases 1 to 8 (October 2026)

From a classical-control workbench to a MATLAB slice. All eight phases were finished;
Part 6's backlog was taken over by the roadmap on 2026-10-27. The simulator phase (Phase 4)
has no section of its own here: the engine is `sim/`, described in `docs/CODEMAP.md`.

**Goal.** Make this the tool you'd reach for instead of MATLAB for two courses — CLACO
(classical, `COURSE MATERIAL/…classical_approach…pdf`, 254 slides, ch1–8) and DYBAC (modern /
state space) — plus a Simulink that actually simulates.


---

### Part 0 — Where the project actually stands

#### 0.1 What exists

| Layer | Files | Lines | State |
|---|---|---|---|
| `core/` engine | 8 modules | ~2 100 | Runs. Numerically wrong in places (§0.3). |
| `ui/` | 12 modules | ~2 700 | Launches, all 6 tabs render without crashing. |
| `tests/` | 6 files, 64 tests | ~500 | All green — but they don't test the things that are broken. |
| `debug_runner.py` | 1 | 341 | 148 pass / 3 fail. Genuinely useful; keep and grow it. |

Verified this session: `python -m pytest -q` → 64 passed. Offscreen GUI smoke test cycles all
six tabs, clicks a block and a signal tap, no exceptions.

#### 0.2 What's missing outright

- **No modern control at all.** No state space, no `A,B,C,D`, no controllability/observability,
  no pole placement, no LQR, no observers, no Kalman, no discrete-time. Zero lines.
- **No Simulink.** `ui/diagram/` draws a *picture* of one fixed architecture. There is no model
  object, no block library, no wire editing, no solver, no scope. `FixedDiagramView.update_block`
  only swaps a TF; nothing on the canvas is editable.
- **No command layer.** No console, no workspace, no scripting. A "MATLAB slice" without a
  command window and a variable workspace isn't recognisable as MATLAB.
- **No project hygiene.** Not a git repo. No `pyproject.toml` / `requirements.txt`, no README,
  no CI. `__pycache__/` and `.pytest_cache/` sit in the tree.

#### 0.3 What's broken — measured, not guessed

These are the reason Phase 1 exists. Each was reproduced this session.

**(a) 6 of 12 closed-loop transfer functions are wrong.**
Solved the loop by hand and compared against `CourseArchitecture.get_closed_loop_tf` at
`s = 0.7 + 1.3j` for `G = 1/(s+1)`, `K₂ = (2s+1)/s`:

| Case | Wrong pairs |
|---|---|
| `K₁ = 1, H = 1` | `di→u`, `n→e` |
| `K₁ ≠ 1, H = 1` | `r→e`, `di→u`, `n→e` |
| `K₁ ≠ 1, H ≠ 1` | `r→y`, `r→e`, `di→u`, `do→u`, `n→u`, `n→e` |

Root causes, in `architecture.py:160-220`:
- `di→u` returns `−S·K₂`; the course equation (slide 157, ch5 19/24) and the algebra both give
  `−S·K₂·G`. Missing plant factor. — `architecture.py:198`
- `n→e` returns `+S`; correct is `−S`. Sign flip. — `architecture.py:219`
- `r→e` returns `S`; correct is `S·K₁`. Feedforward dropped. — `architecture.py:186`
- **Every formula assumes `H = 1`.** `loop_tf()` correctly includes `H`, so `T = L/(1+L)` is
  right, but `r→y = T·K₁` is off by `1/H`, and the `u` row ignores `H` entirely. The `H` block is
  drawn on the canvas and editable — so it is a trap, not a feature.

**(b) Every Bode plot is silently truncated.** The tabs call `setLogMode(x=True)` *and* pass
`np.log10(omega)` as the x data. pyqtgraph takes `log10` again internally, so all ω < 1 become
`NaN` and are dropped; the rest is on a doubly-compressed axis. Reproduced directly:

```
pi.setLogMode(x=True); c = pi.plot(np.log10(w), ...)   →  xDisp range: nan nan
pi.setLogMode(x=True); c = pi.plot(w, ...)             →  xDisp range: -2.0 2.0   ← correct
```

18 call sites across `frequency_tab.py`,
`performance_tab.py`,
`design_tab.py`. Confirmed visually in a screenshot: the
magnitude curve starts a third of the way across the axis. **The low-frequency half of every Bode
plot in the app does not exist.** Margin annotations (`add_vline(np.log10(wc))`) land in the wrong
place for the same reason.

**(c) Internal stability is never checked.** Ch6 1/26 defines closed-loop stability as *all*
closed-loop TFs being stable. The app verdicts on one TF at a time, so an unstable pole/zero
cancellation between `K₂` and `G` reports "✓ Stable". This is exactly the trap the chapter exists
to teach; the tool currently teaches the wrong thing.

**(d) Ziegler–Nichols is unusable.** 3 of 3 failures in `debug_runner`. `zn_ultimate` uses
`root_locus` whose `_find_marginal_gain` returns `nan` for every test system, because
`np.sort_complex` re-sorts roots at each `K` so branch tracking is meaningless. `zn_step` raises
on any plant without dead time — correct in principle, but the app offers no Padé delay to create
one (see (f)), so the button can never succeed.

**(e) `nichols()` M-circles are wrong.** The code admits it in a comment, then plots the *Nyquist*
M-circle mapped naïvely to (phase, dB) — that's a different locus. Use
`ctl.nichols_grid` data or derive properly.

**(f) Dead code / stubs.**
- `pure_delay_pade` returns a **tuple**, not a TF: the conversion is below an unconditional
  `return`. — `tf_utils.py:116`. Nothing calls it.
- `SignalGraph.get_tf(fit=True)` imports `tf_utils.fit_frequency_response`, which doesn't exist.
- `LeadLagParams.alpha` defaults to `10.0` with `is_lead=True`, and `lead_tf` raises on `α ≥ 1`.
  The default construction is an exception.
- `analyse()` catches `ZeroDivisionError` for DC gain, but numpy raises a `RuntimeWarning` and
  returns `inf`/`nan` instead — the guard never fires.

**(g) 15 silent `except: pass` / `except: return` in the UI.** When a computation fails the tab
just goes blank. Debugging is guesswork.

**(h) Usability, from the screenshots.** `_auto_tspan` uses `50/|Re(p)|`, so a pole at −1 gives a
50 s window and the whole transient is squeezed into the left 5% of the plot. The diagram panel is
a 320–520 px column holding a diagram rendered at ~15% of the available area. The metrics table
shows 2 rows of 10.

#### 0.4 One genuinely good thing

`SignalGraph.frequency_response` — the `(I − H·A)⁻¹` matrix solver in
`signal_graph.py:161` — is **correct**. I checked all 12
input/output pairs against hand-solved ground truth: 9 exact, and the 3 `n→*` mismatches are a
pure sign-convention difference (the graph subtracts noise at `architecture.py:287`,
the course diagram adds it), not an error in the solver.

So the *numerical* path is right and the *hand-derived analytic* path is wrong. That inverts the
obvious fix and drives decision D1.

---

### Part 1 — What "MATLAB slice" means here

Scope, explicitly bounded. Everything in **Have** or **Build**; **Won't** is stated so it doesn't
creep back in.

| MATLAB thing | Verdict |
|---|---|
| Control System Toolbox — classical (tf, step, bode, nyquist, nichols, margin, rlocus, routh) | Have, needs fixing |
| Control System Toolbox — modern (ss, ctrb, obsv, place, lqr, kalman, c2d, gram, balred) | **Build** (Phase 3) |
| Simulink — canvas, block library, solvers, scopes, subsystems | **Build** (Phase 4) |
| Command Window + Workspace + scripting | **Build** (Phase 5) |
| LTI Viewer / `sisotool` / PID Tuner style apps | **Build** (Phase 6) |
| Symbolic Math (Routh with free `K`, partial fractions, Laplace) | Partly have; extend |
| Simscape, Stateflow, code generation, HDL, MIMO robust control (H∞, μ) | **Won't** |
| General-purpose numerics (matrix language, `.m` file compatibility) | **Won't** — Python is the language; MATLAB-shaped *aliases* only |

The unifying idea: **one model, many views.** A Simulink model can be linearised into a TF/SS and
land in the analysis tabs; a TF designed in the analysis tabs can be dropped into a Simulink
model. That bridge is what makes it a slice of MATLAB rather than two unrelated apps.

---

### Part 2 — Six decisions to make before writing code

**D1 — The block-diagram graph becomes the single source of truth; derive TFs *exactly*, not per-ω.**
Delete the hand-written formulas in `architecture.py`. Build one `Model` graph and derive any
input→output TF by symbolic linear solve over ℝ(s): build `(I − H(s)·A)` with sympy rational
entries, solve, `cancel` to `N(s)/D(s)`, convert to a `control.TransferFunction`. This gives exact
poles/zeros (so Routh, root locus and pole maps stay correct) and handles any topology including
`H ≠ 1`, which is what breaks today. Keep the existing numeric solver as the cross-check oracle in
tests. *Cost:* ~1 day. *Payoff:* class (a) bugs become structurally impossible, and free-form
Simulink topologies get analysis for free.

**D2 — Write our own simulation engine; do not build Simulink on `ctl.interconnect`.**
`interconnect` works well for the pure-continuous nonlinear case (spiked it: PI + saturation +
plant, 1001 points in 0.13 s, correct clipping). But it **cannot mix timebases** — a continuous
plant and a discrete controller raises `ValueError: Systems have incompatible timebases`. A
Simulink without multi-rate isn't Simulink. Build a proper engine (Phase 4.2) and use
`interconnect` only as a validation oracle for continuous-only models.

**D3 — Keep the fixed course architecture as a *preset*, not as the architecture.**
The ch5 2-DOF diagram is the spine of the course and must stay one click away. But it becomes a
saved `Model` file that the generic engine loads — not a hard-coded class. Prevents the
codebase from forking into "fixed" and "free-form" halves.

**D4 — MATLAB compatibility is aliases, not a language.** *(Superseded: the Script tab
gained a MATLAB translator in Phase 8, and since 0.9.6 the console prompt runs MATLAB
through it too — MATLAB is the default language everywhere, Python the fallback.)*
No `.m` parser. A Python REPL with a preloaded namespace where `tf`, `step`, `bode`, `margin`,
`lqr`, `place`, `c2d`, `stepinfo` behave MATLAB-shaped. Course snippets mostly transcribe;
nobody maintains a parser. If `.m` support is wanted later it's an additive Phase 8.

**D5 — No slycot; use scipy for the linear-algebra gaps.**
Verified: `lqr`, `place`, `acker`, `lqe`, `care`, `dare`, `ctrb`, `obsv`, `c2d` all work without
it. `ctl.gram` raises `ControlSlycot`. Wrap `scipy.linalg.solve_continuous_lyapunov` /
`solve_discrete_lyapunov` ourselves — 20 lines, avoids a Fortran toolchain on Windows.
Also note `ctl.d2c` does not exist in 0.10.1; implement it.

**D6 — Errors surface, always.**
Replace all 15 silent handlers with a `@guard` decorator that draws the traceback into the panel
and logs it. A blank tab must become impossible.

---

### Part 3 — Target structure

```
app.py
src/evans/
  core/
    tf_utils.py        (fix: pade, dc_gain; add partial fractions, Laplace pairs)
    model.py       NEW  Model/Block/Port/Connection — the one graph type
    algebra.py     NEW  exact symbolic I/O transfer functions over the graph  [D1]
    internal.py    NEW  internal stability, hidden modes, pole-zero cancellation  [0.3c]
    timeresp.py        (fix: _auto_tspan, settling on non-convergent)
    freqresp.py        (fix: nichols M-circles; migrate off deprecated ctl.bode)
    stability.py       (fix: root-locus branch tracking; add Jury)
    performance.py     (keep)
    tuning.py          (fix: lead/lag defaults; rebuild Z-N on fixed root locus)
    statespace.py  NEW  ss, tf↔ss, canonical forms, similarity, minreal
    structural.py  NEW  ctrb/obsv, PBH, Kalman decomposition, Gramians, balred  [D5]
    statefbk.py    NEW  place, acker, LQR, LQI, servo augmentation, Nbar
    observers.py   NEW  Luenberger, reduced-order, Kalman, separation principle
    discrete.py    NEW  c2d/d2c, Jury, discrete rlocus, deadbeat
    sim/           NEW  the Simulink engine  [D2]
      blocks/          library: sources, continuous, discrete, math, nonlinear, routing, sinks
      compile.py       flatten subsystems, classify, sort, detect algebraic loops
      solver.py        fixed/variable step, multi-rate scheduler, zero-crossing events
      linearize.py     numerical Jacobian about an operating point → ss  (the bridge)
      io.py            .fmdl JSON save/load
  ui/
    plots.py           (fix: log-axis contract; BodeAxisItem with decade ticks)
    diagram/           rewritten as the live canvas: palette, wiring, undo, params
    console/       NEW  REPL dock, workspace browser, figure windows  [D4]
    tabs/              existing 6, fixed + 5 new modern-control tabs
tests/
  golden/          NEW  analytic ground truth (2nd-order metrics, known margins, LQR on a
                        textbook plant) — the tests that would have caught §0.3
docs/
```

---

### Part 4 — Phases

Each phase ends with a stated acceptance test. Estimates are focused working days.

#### Phase 1 — Correctness ✅ **DONE**

1. ✅ `core/model.py` + `core/algebra.py`: exact symbolic I/O TFs over a graph. [D1]
2. ✅ `CourseArchitecture` ported onto it; the 12 hand-derived formulas deleted.
3. ✅ Log-axis contract fixed in `plots.py` — `make_freq_plot` / `plot_freq` /
   `freq_vline` / `freq_marker` / `freq_text` all take **raw ω**, with a `LogFreqAxis`
   giving decade majors and 2…9 minors.
4. ✅ `core/internal.py`: internal stability over all 12 TFs, hidden-mode and
   cancellation detection, plus a `deceptive` flag for the case where the reference
   response looks clean and the loop is not.
5. ✅ `_auto_tspan`, root-locus branch tracking (Hungarian assignment), exact
   `marginal_gain` via sympy, `pure_delay_pade`, `LeadLagParams`, Nichols M-contours,
   `dc_gain`.
6. ✅ `@guard` + `ErrorBanner`; all 15 silent handlers gone.
7. ✅ Migrated off deprecated `ctl.bode(plot=False)`.

**Also found and fixed during the work** (not in the original plan):
- `ctl.stability_margins` returns **six** values `(gm, pm, sm, wpc, wgc, wms)`; slicing
  the first four silently reports the stability margin as a crossover frequency.
  Now unpacked in exactly one wrapper.
- `compute_step_metrics` estimated `y∞` from the tail of a finite simulation, biasing
  every settling/rise time by ~6%. Now uses the exact `amplitude·G(0)` when stable.
- `guard` nesting: an inner guard's banner was cleared by the outer guard's success
  path. Fixed with a generation counter.
- Design tab could build an invalid lead/lag (α on the wrong side of 1); α is now
  constrained to the selected structure.

**Acceptance — met.** `tests/golden/` asserts all 12 closed-loop TFs against hand-solved
algebra for `K₁≠1, H≠1` *and* against the independent numerical solver; 2nd-order
`Mp`/`tp`/`ts`/`tr` against the ch.4 closed forms; margins against
`control.stability_margins` and analytic values (`1/(s+1)³` → GM 18.06 dB at √3);
`Ku=8, ωu=√3` exactly; no NaN below ω=1. **210 tests pass** (was 64).
`debug_runner.py`: **153 pass, 0 errors** (was 148/3).

#### Phase 2 — Make the classical half genuinely good ✅ **DONE**

- ✅ Layout: left panel widened to 420–760 px and the diagram height capped, so a 3.3:1
  diagram no longer renders at 15% of a tall empty column; `fit_view` resets the
  transform and double-click re-fits. Metrics table sized for all ten rows.
- ✅ Symbolic Routh now **reduces the conjunction** of first-column inequalities to an
  interval: `0 < K < 6`, `-1 < K < 8`, `K > 1`. Cross-checked against `marginal_gain`.
- ✅ Padé delay wired into the block editor as two new modes — *Pure delay (Padé)* and
  *FOPDT (delay + lag)* — which is what makes the Z-N reaction-curve button reachable.
- ✅ Bode templates (gabarits, ch.6 25–26/26 and ch.7 17/20): low-frequency `|S| ≤ s_d`
  and high-frequency `|T| ≤ t_n` drawn as forbidden regions on `|L|`, with an
  infeasibility warning when they overlap.
- ✅ Bode–Freudenberg (ch.7 18/20) computed, not just asserted: `∫ln|S|dω` evaluated on
  a three-segment grid, verified against `π·Σ Re(pₖ)` to 4e-8 for an RHP pole and 4e-5
  for a stable plant. Amplified bands shaded on the trade-off plot. Refuses when the
  closed loop is unstable, since the theorem assumes otherwise.
- ✅ `core/report.py` MATLAB-style text report; `core/session.py` with a versioned
  format, v1 back-compatibility, and all-or-nothing loading. Export menu: copy report,
  save report, export tab as PNG.
- ✅ Corrected `|S| + |T| = 1` → `S + T = 1`; the magnitudes satisfy `|S|+|T| ≥ 1`, and
  the sum is now plotted so the inequality is visible.
- ✅ `factored_str` collapses repeated roots to powers and drops a unit denominator:
  `1/(s+1)³` instead of `(s² + 2s + 1)(s + 1)`.

#### Phase 3 — Modern control ✅ **DONE**

Five core modules, each tested before any UI existed:

| Module | Contents |
|---|---|
| `core/statespace.py` | construction, tf↔ss, similarity transforms, controllable/observable/**modal** forms, minimal realisation, per-mode residues, modal response decomposition |
| `core/structural.py` | ctrb/obsv + ranks, **PBH test per mode**, stabilizability/detectability, Gramians, Hankel singular values, balanced realisation and reduction with its error bound, Kalman decomposition |
| `core/statefbk.py` | robust pole placement, Ackermann, LQR (with the Riccati solution), LQI, `Nbar` reference scaling, control-effort extraction |
| `core/observers.py` | Luenberger, reduced-order, Kalman filter, observer-based compensator, separation-principle verification, estimation-error response |
| `core/discrete.py` | c2d (5 methods, with prewarp), **d2c** (absent from python-control), Jury criterion, deadbeat, sample-rate sweep, z→(ζ, ωn) |

**UI** — one **Modern** tab with five sub-views (State Space · Structure · State
Feedback · Observer/Kalman · Discrete) over a single shared `ModernContext`. Grouped
rather than five top-level tabs, which would have made the tab bar unreadable. Editing
or reducing the model anywhere updates every view, and a design made for the previous
model is cleared rather than silently kept at the wrong dimension. Bridges both ways:
**← Load plant G(s)** and **Send to analysis →**.

**Acceptance — met.**
- LQR on the ch.2 satellite reproduces the analytic Riccati solution
  `K = [1/√R, √((2√R+1)/R)]` to **1e-9** at three weightings, and the returned `P`
  satisfies the ARE to 1e-9.
- `place` and `acker` agree to 1e-7 and both hit the requested eigenvalues to 1e-9.
- `c2d` → `d2c` round-trips to **1e-13** across three plants and two rates.
- A non-minimal realisation is correctly flagged, and `minimal()` reduces it while
  preserving the transfer function to 1e-9.
- The separation principle is *verified*, not asserted: 1.2e-12 mismatch.
- Balanced reduction stays inside the Hankel bound `2·Σσ` at every order.

**Four slycot dependencies routed around** (decision D5 turned out to reach further than
expected — `control.gram` was only the first):
- `minreal` → SVD staircase projection onto the controllable subspace, then its dual.
- `gram` → `scipy.linalg.solve_continuous_lyapunov`.
- `canonical_form(..., "modal")` → eigendecomposition with 2×2 real blocks for
  conjugate pairs.
- `d2c` does not exist at all → matrix logarithm for ZOH, with an explicit refusal when
  no real continuous equivalent exists.

**Bugs found while building:**
- Balancing divided by `√σ` without checking minimality, so a redundant state produced a
  singular transform and silent nonsense rather than an error.
- `_psd_sqrt` via Cholesky failed on a semi-definite Gramian — a perfectly reducible
  system raised `LinAlgError`. Now a symmetric eigendecomposition.
- `control_effort` returned `(1, N)` rows for a 2-output system, which no plotting call
  accepts.
- Qt's `valueChanged` passes the new value into slots also connected to argument-less
  signals, so the Discrete view's refresh raised `TypeError` on every spin-box change.
- `MatrixEditor` parsed inside a Qt slot, outside any `@guard`, so a typo in A escaped as
  a crash instead of reaching the error banner. It now emits raw text and the guarded
  view parses it.
- Eigenvalue plots autoscaled their imaginary axis to round-off (±6e-6), so three
  coincident real poles appeared spread across the plot. `frame_poles` floors the
  imaginary range at a fraction of the real one.

#### Phase 5 — MATLAB shell ✅ **DONE** · [D4]

**`src/evans/console/`** — the API, testable with no display:
- `api.py` — **~60 MATLAB-shaped commands** in nine groups. Not just names: the
  *shapes* match, which is what makes transcription work. `stepinfo` returns MATLAB's
  field names, `margin` returns `(Gm, Pm, Wcg, Wcp)` with `Gm` in absolute units and the
  frequencies in MATLAB's confusing order, `damp` displays a table, `allmargin` adds the
  modulus margin MATLAB omits. `s` is the Laplace variable, so `G = 1/(s**2+2*s+1)`
  works. Every command delegates to the same core functions the tabs use — a console
  that disagreed with a tab would be worse than no console.
- `figures.py` — a plot command builds a **`FigureSpec`** and hands it to the installed
  *sink*. The UI installs one that opens a docked figure; the default just records. That
  is what keeps `step(G)` runnable from a headless script and drawable in the window
  from one implementation.
- `interpreter.py` — persistent namespace, captured output, `ans`, statement-by-statement
  script execution so a failure names the line that stopped it.

**`src/evans/ui/console/`** — command window with transcript, ↑/↓ history, Tab
completion (user names before commands) and Shift+Return continuation; workspace browser
that lists *user* variables only and opens a system in the analysis tabs on double-click;
a capped figure dock; a script editor running against the same workspace (F5).

**Two bridges**, both live rather than copies: the console starts with `G`, `K2`, `arch`
and `model` already bound, so `arch.set_block('G', tf([3],[1,3]))` at the prompt changes
what the tabs analyse. View ▸ *Send current plant to the console* adds `L` and `T`.

**MATLAB habits: accommodated, translated or explained.** A trailing `;` suppresses the
echo. `%` becomes a comment — but only when the line does not already parse, so a real
modulo survives. The rest are **not** silently rewritten, because guessing would change
meaning; each gets a message naming the fix instead:
`[1 2 3]` → "needs commas", `s^2` → "Python uses ** for powers" (caught at *run* time,
since `^` is valid Python), `end` in an index, `~=`, and a case-slipped name.

**The nargout problem.** MATLAB chooses between drawing and returning by counting output
arguments; Python cannot see that. Rather than pick one, the commands return the data
*and* draw, with a one-line `repr` — so `step(T)` at a prompt shows
`<time response: 2000 points over 0…22>` instead of two thousand numbers, and
`t, y = step(T)` still unpacks. `damp` uses the same trick to be a table and a triple at
once.

**Acceptance.** 58 tests: every advertised command exists and is callable, `stepinfo`
reproduces the ch.4 overshoot, `margin` matches the analytic `Gm = 8` at `ω = √3`,
`errconst` and `lqr` agree with the core modules, every figure kind renders, and the
console survives an error and keeps its namespace.

#### Phase 6 — The "apps" ✅ **DONE**

1. ✅ **LTI Viewer** — `core/viewer.py` + `ui/apps/lti_viewer.py`. Any set of systems, seven
   response types, right-click to add characteristics (the MATLAB gesture) with the menu
   offering only the ones that mean something for the response on screen.
2. ✅ **Control System Designer** — `core/designer.py` + `ui/apps/designer_app.py`. Drag a
   closed-loop pole on the root locus; Bode and step follow. Compensator poles/zeros editable,
   plus "set K for ζ" and "set K for overshoot".
3. ✅ **PID Tuner** — `core/pidtune.py` + `ui/apps/pid_tuner.py`. Response-time and
   transient-behaviour sliders, before/after overlay, and a readout that says what each slider
   actually sets.
4. ✅ **Snapshot/compare generalised** — `core/collection.py` + `ui/apps/snapshots.py`. The bar
   sits above the tabs, so a snapshot is of the *architecture*, not of whichever panel is open;
   Compare hands the stored designs to the LTI Viewer.
5. ✅ Console commands `pidtune`, `ltiview`, `sisotool`, `pidtuner`, through an **app sink**
   mirroring the figure sink — so the API stays Qt-free and a typed command and a clicked menu
   item reach the same window.

**Three decisions worth recording.**

*The tuner solves, it does not search.* At the target crossover the controller's required
magnitude and phase are both known, so a PI (two free parameters) is determined outright and a
PID spends its third on the classical `Ti = 4·Td`. The achieved margin is therefore **exact**:
`margin(C·G)` returns the requested `ωc` and `φm` to 1e-14. Where a structure cannot meet a
target — a PI asked to *add* phase — it refuses and names the reason instead of returning gains
that do something else.

*The locus is computed at unit gain*, so it does not move when the gain does. Dragging a pole is
then a position on a fixed curve, which is what makes the gesture legible; `evaluate()` takes the
locus back as an argument so a drag costs no root solves.

*A dragged point is projected onto the locus*, not fed to `K = 1/|L(s)|`. Off the locus that
formula answers a different question, and the reported distance says how far off the request was.

**Acceptance.** 79 tests (511 total, up from 432) and 22 more `debug_runner` checks (175, 0
errors). The golden values are analytic: ζ = 0.5 on `1/(s(s+1)(s+2))` gives **K = 28/27** exactly
(hand-derived in the test's docstring), the overshoot and damping entry points agree to 1e-5, a
known gain round-trips through `point_to_gain` to 1e-10, and the locus crossing comes back as
K = 6, ω = √2.

**Bugs found while building it.**

- **A long plot title silently blanks its panel.** A pyqtgraph title is a `LabelItem` whose
  *minimum* width is the text width, so a 63-character title laid a 434-pixel panel out 1080
  wide and pushed every curve off the right-hand edge. Nothing raised; the values were all
  correct; the plot just looked empty. Fixed centrally in `plots.set_title`, which caps the
  label so the view box drives the layout — this also repaired the console figure view's
  root-locus and Nyquist titles, which had the same defect since Phase 5.
- **Qt flattens a `str`-mixin enum.** `QComboBox.itemData` stores the member in a `QVariant` and
  returns a plain `str`, which compares and hashes equal to the member — so every dict lookup
  still worked and the only symptom was `.value` raising three calls later, in a different file.
- **`_new_session` left stale architecture references** in the snapshot bar and the console, so
  a snapshot taken afterwards would have been of a plant no longer on screen.
- **The neutral crossover is wrong for a PI.** Defined as "where the controller needs no phase",
  it is right for a PID but gives a PI `Ki ≈ 1e-6` — a P controller wearing a PI's name. Each
  structure now aims at the phase it can actually supply.

#### Phase 7 — Course content ✅ **DONE**

A **Lessons** menu with one worked example per chapter (ch2 satellite, ch3 NMP undershoot, ch4 the
second-order family, ch5 the 2-DOF architecture, ch6 margins and M-circles, ch7 the waterbed, ch8
Ziegler–Nichols). Each loads a model, opens the right tab, and shows a note.

**The decision that makes this worth having.** A lesson contains no prose about numbers. It
contains `Claim` objects — a sentence, a *probe* that measures the quantity from whatever model is
loaded, and the value the theory predicts. The panel shows predicted beside measured, and
`test_lessons.py` checks every claim of every lesson. A note that stops being true fails the build
instead of quietly misleading a student, and changing the plant turns the ticks into crosses in
front of you, which is a better demonstration than a paragraph.

Claims carry a `mode` — `equals`, `at_least`, `at_most` — because some of the course's results are
bounds. Ch.3's undershoot theorem says *Mu > 1/(e^{c·ts} − 1)*; pinning that to a number would be
asserting the simulation rather than the theorem.

**Acceptance.** 60 tests. 29 claims across 7 lessons, several exact: ωc = √(2^⅔ − 1) and
PM = 180° − 3·arctan ωc for ch6, Pc = 8 and Tc = 2π/√3 for ch8, Mp = exp(−πζ/√(1−ζ²)) for ch4.
Plus the arguments the notes make, checked independently — that *no* proportional gain stabilises
a double integrator (not just the one loaded), and that an unstable pole makes ∫ln|S| = π·Σ Re(pᵢ).

**Two claims of mine that were wrong, and the code was right.**

- "Changing K₁ leaves every closed-loop pole where it was" — false. K₁ is in the reference path, so
  its own pole genuinely joins the r→y response. What is true is that K₁ cannot move the roots of
  1 + L, which is what the claim now measures.
- Ch.6 at K₂ = 1 has |L(0)| = 1 exactly, so the loop *starts* on the 0 dB line and never crosses
  it: no gain crossover, and therefore no phase margin and no delay margin. Not a bug — the
  quantities are defined at a crossing that is not happening. The lesson now uses K₂ = 2 and makes
  the degenerate case an exercise.

#### Phase 8 — Packaging ✅ **DONE**

`git init`, `.gitignore`, `.gitattributes`, `pyproject.toml`, README, and the repository published
at [github.com/leo-01000111/evans](https://github.com/leo-01000111/evans). Then:

1. ✅ **`--check`**, a headless self-test (`src/evans/selftest.py`). Its payload is not smoke
   checks: it runs the course lessons' analytic claims, so a pass means the numbers agree with the
   theory rather than merely that nothing raised. Exit code is the failure count, so
   `app.py --check && deploy` does what it looks like it does.
2. ✅ **CI** — ruff, pytest on Linux *and* Windows, then `app.py --check`. The Linux job installs
   the Qt runtime libraries PySide6 links against even offscreen.
3. ✅ **PyInstaller** one-*folder* build (`packaging/evans.spec`). One-file unpacks the whole
   Qt runtime on every launch; one-folder starts immediately. It builds two entry points over one
   bundle — `Evans.exe` windowed and `Evans-check.exe` console, because a windowed
   executable on Windows has no stdout and `--check` there would set an exit code and print
   nothing.
4. ✅ **ruff clean**, from 301 violations to zero. 225 were auto-fixed, ~20 were real dead code,
   and the rest are configured off *with a stated reason each* rather than silently.

**Acceptance.** `ruff check .` passes. 589 tests. `app.py --check` reports 41/41 in 5.5 s, and
the *frozen* build passes its own self-test.

**What the linter caught that the tests did not.** A blanket rename of unused loop variables hit
three loops in `solver.py` that *do* use the variable — `F821 undefined-name`, in code paths the
suite does not reach. That is the argument for the linter in one example.

**What the frozen build caught that nothing else did.** Three defects in a row, none visible from
the source tree:

1. `collect_submodules("control")` reaches `control.tests`, which imports pytest, whose plugin
   discovery then reaches whatever else is installed — torch, jax, OpenCV, transformers. **1.5 GB**
   from a 340 MB application. Dropped; the static scan already follows what this code imports.
2. Excluding matplotlib and python-control's plotting modules looked free — this app draws with
   pyqtgraph and never calls them. But `control/__init__.py` imports `ctrlplot`, `freqplot`,
   `timeplot` and five more unconditionally, so `import control` became `ModuleNotFoundError`.
   matplotlib is a hard runtime dependency of python-control 0.10. Same for `PySide6.QtTest`,
   which pyqtgraph imports — caught by a test before it reached a build.
3. A Windows console is cp1252 and the report is full of ζ, ω and −, so printing raised
   `UnicodeEncodeError` *inside* a check's `try` block: a display problem recorded as a
   correctness failure, which is a lie about the build. The development shell is UTF-8, so the
   source tree never hit it.
4. **The windowed build would not launch at all.** A GUI executable on Windows has *no standard
   streams* — `sys.stdout` and `sys.stderr` are `None` — and numpy's `f2py/cfuncs.py` does
   `errmess = sys.stderr.write` at import time, reached through `scipy.linalg`. So the launch died
   with `AttributeError: 'NoneType' object has no attribute 'write'` before the window appeared.
   Fixed with a runtime hook (`packaging/rthook_stdio.py`) that supplies discard streams for every
   package at once rather than patching them one by one.

   **The verification hole matters more than the bug.** The self-test passed, and CI was written to
   run it — against `Evans-check.exe`, the *console* build, which does have streams. The
   entry point people actually double-click was the one never tested. CI now self-tests both, and
   a test asserts that it does.

**Deliberately deferred, not overlooked.** `B905` (`zip(..., strict=True)`) is switched off with a
note. Fifteen call sites, mostly in the solver, where a length mismatch between ports and widths
would be a genuine bug — but turning it on blind converts working code into raising code, so it
wants a per-site audit rather than a flag.

---

### Part 5 — Sequencing, risk, and what I'd cut

**Order:** ~~1 → 2 → 4 → 3 → 5 → 6 → 7 → 8~~ — **all eight phases complete.** Phase 4 (Simulink) before Phase 3 (modern control),
because Phase 4 depends on the Phase-1 graph while it's fresh, and because Phase 3's tabs are
additive and low-risk. Total ≈ **28–40 focused days**. Phases 1+2 alone (≈ 1 week) turn a tool
that quietly prints wrong numbers into one you can trust.

| Risk | Mitigation |
|---|---|
| Symbolic TF derivation too slow on big graphs (D1) | Cache per (model-hash, port-pair); fall back to the numeric solver above ~20 blocks |
| Algebraic loops in user-drawn models | Detect at compile, name the cycle on the canvas, offer "insert unit delay / memory block" |
| Stiff models hang the UI | Run the solver on a `QThread` with a progress bar and a cancel button |
| Scope with 1e6 points is unusable | Downsample for display, keep full data for export |
| Phase 4 sprawls | Ship the block table above and stop. Lookup tables, buses and Stateflow are not in scope |

**What I'd cut if time runs short:** Phase 6 apps (nice, not load-bearing), the Python Function
block, `balred`/Hankel, PRBS and chirp sources, and the script editor — keep the console.

**What I would not cut:** Phase 1. Every hour spent on features before the 6 wrong transfer
functions and the truncated Bode plots are fixed is an hour spent making a confident liar.

### Part 6 — Backlog: large features, not scheduled

> **Superseded 2026-10-27 by [ROADMAP.md](ROADMAP.md)**, which ranks every remaining gap
> into phases with TODOs. The table below is kept as history.

Written down 2026-10-16 from a survey of Octave, Scilab/Xcos, OpenModelica, Simulink, Pluto and bdsim.
None of these is in the current round.

| Feature | What it means | Who does it |
|---|---|---|
| ✅ Symbolic maths | `syms s`, `laplace`, `ilaplace`, `simplify`, `subs` on formulas instead of numbers, via SymPy (already a dependency for block algebra). **Done 2026-10-27**, see below. | MATLAB Symbolic Toolbox, Octave `symbolic` |
| Code-first models | Build a Model-tab diagram from a script (`m = Model(); m.add(Gain(2)); m.connect(...)`), round-tripping with the canvas; export diagrams to SVG/Graphviz. | bdsim |
| ✅ Stiff solvers + events | BDF/Radau via `solve_ivp` for stiff models, zero-crossing detection for relay/saturation/switch blocks, progress + abort on long runs. **Done**, see below. | Simulink `ode15s`, OpenModelica DASSL |
| Browser build | Run the Qt-free core (numpy/scipy, FigureSpec sinks) in a web page via Pyodide — nothing to install. | mat2py, Octave Online |

Deferred medium features (wanted, not crucial): variable editor, compare simulation runs,
model workspace + parameter sweep, log a signal from a wire, `sim('model.fmdl')`/`set_param`
from scripts, live parameter sliders.

#### What became of two of them (2026-10-27)

**Stiff solvers and events were already in the engine** by the time this was picked up, and
the table had not caught up: Radau, BDF and LSODA, with Simulink's names mapped onto them;
terminal zero-crossing events with latched modes for every discontinuous block; a progress
bar and a Stop button on a worker thread. One gap was real. Progress, and so Stop, was only
checked at sample hits, and a purely continuous model is one span from 0 to `t_end`: the bar
sat at 0 % and Stop waited for the run to finish. The solver now reports from inside the
right-hand side, throttled to every 0.1 s of wall time rather than by simulated progress, so
a stiff model grinding at one instant still reaches Stop.

**Symbolic maths** is `console/symbolic.py`. A symbolic value is a `Sym` wrapping a SymPy
expression or matrix, printed as MATLAB prints it (`s^2`, `heaviside(t)`, `[x, 1]`). The
runtime sends any operator with a `Sym` side to `symbolic.binary`, which keeps `*` and `.*`
apart; `exp`, `diff`, `inv`, `det`… switch to their symbolic meaning only when an argument
is symbolic. Covered: `syms` (with assumptions), `sym`, `str2sym`, `laplace`, `ilaplace`,
`simplify`, `expand`, `factor`, `collect`, `partfrac`, `numden`, `subs`, `diff`, `int`,
`limit`, `taylor`, `solve`, `sym2poly`/`poly2sym`, `double`, `vpa`, `pretty`, `latex`,
`isAlways`, `heaviside`, `dirac`, `matlabFunction`, `fplot`, and indexing, concatenation
and matrix algebra on symbolic matrices (`C*inv(s*eye(2) - A)*B`). Not covered: symbolic
functions (`syms y(t)`), and so `dsolve`; `ztrans`.

Two places where SymPy's answer is not MATLAB's had to be bridged. `ilaplace` substitutes a
positive `t` so the result has no `heaviside(t)` factor, as MATLAB writes it, but `laplace`
must *not*: a positive `t` makes `dirac(t)` zero before it is integrated. And a two-sided
`limit(1/x, x, 0)` is SymPy's complex infinity, MATLAB's `NaN`.

### Part 7 — Next up (from first hands-on use, 2026-10-16) ✅ **DONE**

1. **Live tab still shows the bottom figure area.** In a live script figures are inline under
   their cell, so the Console's figure strip below is redundant there. Decide: hide it while
   the Live tab is active (keeping "Open in figures" as the way to pop one out larger), or
   argue for keeping it — and record the reasoning either way.
2. **Export report → PDF doesn't work.** Find out why: no TeX engine on PATH (expected
   fallback is HTML plus an install hint — check that message appears), the engine search
   missing MiKTeX's install folder, the background build failing silently, or the .tex not
   compiling. Make the failure visible and the success path work with MiKTeX and tectonic.
3. **Model canvas: middle-mouse-button drag pans the canvas**, as in Simulink.
4. **Script re-run figure bugs** (the clear-and-rerun from round one):
   - Figure numbers keep counting up across runs (3, 4 instead of 1, 2). A full Run that
     clears the previous run's figures should restart numbering, as MATLAB's `close all`
     does.
   - Split puts them in the wrong order after several runs: run 1 gives 1 left / 2 right, run
     3 gives 6 left / 5 right. The older figure should stay left, the newer one right.
   - *Move ↔* does nothing different from pressing Split again when already split. It should
     swap the shown figure to the other side (or be removed if Split already covers it).
5. **Make the repo usable from a fresh clone:** fix the Ubuntu-only algebraic-loop test
   failure so CI is green; add a README Quick start (clone → venv → `pip install -e ".[dev]"`
   → `python app.py` → `pyinstaller …`); choose an open licence and add `LICENSE` (pyproject
   says "Proprietary"); add `.claude/` to `.gitignore`; move `debug_runner.py` and the
   planning docs out of the root; set a repo description; tag a version so CI publishes the
   exe as a GitHub Release anyone can download.

#### How Part 7 was resolved (2026-10-20)

1. **Hidden on the Live tab.** A live script's figures already sit under the cell that drew
   them, which is where they are read; the strip below repeated them at a smaller size and
   took a third of the height from the document. Keeping it would only have helped for
   zooming and saving, and a window does both better. So the strip hides while the Live tab
   shows, and the cell button became *Open in window*, which opens the figure in its own
   window (its *Dock* button still files it in the figure area for later).
2. **The cause was latexmk.** It was tried first, and MiKTeX's latexmk is a Perl script that
   MiKTeX installs without Perl, so every export failed while pdflatex worked. latexmk is
   now last and only used when Perl is found; pdflatex and xelatex run twice. The search
   also covers MiKTeX's and TeX Live's default folders, MiKTeX installs missing packages
   without a prompt, a failing engine falls through to the next, and if all fail the HTML is
   written too and the dialog shows TeX's own `!` error line.
3. **Middle-drag pans** the Model canvas, over blocks and wires too, without disturbing a
   wire that is half drawn.
4. **Figure numbers** are the lowest free number, as in MATLAB, so a cleared run starts at 1
   again. **Split** pairs the selected figure with its neighbour and always puts the newer
   one right — the reported 6-left/5-right came from Split moving whichever tab was
   selected, and from unsplitting appending tabs out of order (tabs now keep drawing order
   on both sides). **Move ↔** swaps the two shown figures when moving one would empty its
   side, instead of folding the split away as Split already does.
5. **Fresh clone:** MIT `LICENSE`; README Quick start; `.claude/` ignored; the plans moved to
   `docs/`, `debug_runner.py` to `tools/`; CI publishes a GitHub Release from a `v*` tag, and
   no longer waits six hours on a hung test.

### Part 8 — Help, navigation, several scripts, an assistant (decided 2026-10-22)

1. **An integrated help window.** A separate top-level window, opened through
   `ui/help.py`'s `open_help(topic)` (the one place every route to help already goes).
   Its pages are hand-written, for the app only. The website keeps its generated reference.
   They cover the 88 console commands in `api._GROUPS` and the MATLAB basics scripts lean
   on (`zeros`, `plot`, `linspace`, `disp`…). Agents draft each page from the code, with a
   runnable example, and they are reviewed in batches before they land.
2. **Hover for syntax, Ctrl+click to go.** Hovering a function shows its syntax in a popup
   (the table in `ui/code/signatures.py`). Ctrl+click on a built-in opens its help page. On
   a local function it jumps to the definition in the same script. On a function defined in a
   `.m` file in the current folder or on the path, it opens that file in a new tab at the
   function.
3. **Several scripts at once, in the Script editor only** (live scripts stay single). Tabs
   with an unsaved-changes marker, and a Save / Discard / Cancel prompt on closing a tab or
   quitting. *Untitled* tabs until the first save. The same tabs reopen on restart, at the
   same cursor. The debugger follows into files: breakpoints in any tab, and stepping into a
   function in another `.m` file opens its tab and pauses there.
4. **An assistant on OpenRouter**, not Claude: Anthropic does not allow a third-party app to
   offer claude.ai subscription sign-in, and driving the user's own Claude Code is a grey
   area for a public download. Instead it is a dockable side panel, on free OpenRouter
   models: a default, plus a picker that lists the current free ones. The key comes only
   from `OPENROUTER_API_KEY` and is never stored. To keep token use low, a request carries
   only the selection (or the `%%` section at the cursor), a workspace summary (names, types
   and sizes, never values) and the last error. It can propose an edit to the active script
   or cell as a diff to accept or reject, and propose a console command that runs only once
   approved. It works in the console, the script and the live script.

**How it is divided:** the help window and its pages (1) and the assistant (4) each get a
session of their own. Several scripts (3) and then hover / Ctrl+click (2), which opens files
in 3's tabs, are done in the main session. The assistant's panel and client are built
standalone first. Its hooks into the editor and console land after 3, which rewrites
`ScriptEditor`.

---

## 3. The UI redesign, UI-1 to UI-8 (October 2026)

The interface plan that followed the v2 plan. It is kept for its principles, its
information architecture and what was found while building it. Phase 8 (part 6) later
replaced its docks with side panels and dissolved the three apps into the Design tab and
the panes; where the two disagree, Phase 8 is what was built. UI-8's last item, moving
the classic analysis tabs onto the shared design system, was done on 2026-11-29 (part 6).

### Purpose

Evans already has a strong functional foundation: classical and modern control analysis, a block-diagram simulator, a MATLAB-shaped command window, lessons, plotting, design tools, and packaged builds. The main weakness is not missing functionality; it is that the interface has grown organically around an older six-tab layout.

This plan redesigns the application around a clearer mental model:

> **One control system, three workspaces, arrangeable panels, and a UI that remembers how the user works.**

The redesign should preserve the numerical engine and existing capabilities while making the application easier to understand, more usable on ordinary screens, and more coherent as a desktop engineering tool.

### Current problems

The current UI is centered on a permanent left-hand architecture panel and a flat tab bar in `src/evans/ui/mainwindow.py`. This causes several measurable problems:

- The application can require approximately 2038 px of horizontal space because the Simulink toolbar is one unbreakable row.
- The permanent architecture/BlockEditor column consumes space on every analysis screen, including Simulink and Modern Control.
- Eight top-level tabs mix three different concepts: views of one analysis model, a block-diagram modeling environment, and a state-space workbench.
- LTI Viewer, Control System Designer, and PID Tuner behave as separate top-level windows instead of parts of one workflow.
- Emoji tab labels can render as missing-glyph boxes and are not a reliable accessible navigation mechanism.
- Important model and stability information is hidden in the status bar and displayed as coefficient arrays rather than readable transfer functions.
- The snapshot bar is always visible despite being an occasional workflow feature.
- Simulink block parameters use modal interactions, making it difficult to edit a block while keeping the diagram visible.
- Window geometry, dock positions, splitter sizes, and workspace state are not persisted.
- Panels do not follow one consistent spacing, typography, or density system.

### Design principles

1. **Preserve functionality.** This is a UI redesign, not a numerical rewrite. Existing analysis, simulation, console, lesson, export, and design features must remain available.
2. **Make the current model obvious.** The user should always know what plant/controller is loaded and whether the system is stable.
3. **Optimize for normal screens.** The application must work at 1280×720 and remain comfortable at 1920×1080.
4. **Use progressive disclosure.** Frequently used actions remain visible; advanced settings live in expandable panels, menus, or docks.
5. **Prefer one main window.** Related tools should be dockable panels rather than disconnected windows.
6. **Use one visual rhythm.** Shared spacing, panel headers, controls, icons, status badges, and error states should be implemented centrally.
7. **Keep state alive.** Switching workspaces or panels should not destroy the user's current analysis or model.
8. **Make errors actionable.** A failed calculation should explain what happened and how to recover; blank panels are not acceptable.

### Target information architecture

Replace the current eight-peer tab structure with three top-level workspaces.

```text
Evans
├── Analyse   Current control system: plots, metrics, stability, design, lessons
├── Model     Simulink-style block-diagram editor and simulation
└── Console   Command window, workspace, scripts, and figures
```

Suggested navigation:

- A compact left navigation rail or sidebar.
- Text labels plus bundled icons; no emoji as the primary navigation mechanism.
- `Ctrl+1` — Analyse
- `Ctrl+2` — Model
- `Ctrl+3` — Console
- A `View → Reset layout` action.

Each workspace owns its panel arrangement and restores it independently.

### Visual design system

Create shared UI primitives and styling rather than styling each tab independently.

#### Spacing and layout

Use a small spacing scale:

- 4 px — compact internal spacing
- 8 px — standard control spacing
- 12 px — section spacing
- 16 px — major panel spacing

Prefer layouts that can shrink gracefully. Avoid fixed widths unless they are required for legibility.

#### Shared components

Create reusable components such as:

- `PanelHeader`
- `SectionCard`
- `MetricCard`
- `StatusBadge`
- `ToolbarGroup`
- `ContextBar`
- `EmptyState`
- `ErrorBanner`
- `PropertyEditor`

#### Typography and labels

- Use consistent heading levels.
- Use plain-language action labels.
- Keep technical notation in plot labels and model summaries where it helps.
- Replace coefficient-array summaries with factored, readable expressions.
- Do not rely on emoji to communicate meaning.

#### Status and severity

Use consistent visual states:

- Neutral / informational
- Success / stable
- Warning / incomplete or undefined
- Error / failed computation
- Critical / unstable system

Color should not be the only indicator; pair badges with text and accessible symbols.

### Error and feedback behavior

The existing guarded-panel/error-banner foundation should be extended consistently.

Every analysis panel should provide:

- A useful empty state before the first calculation.
- Inline validation for invalid inputs.
- A clear explanation when a metric is undefined.
- A recoverable error message instead of a blank plot.
- An expandable technical-details section for debugging.
- Progress and cancellation feedback for long simulations.

Example:

```text
Phase margin is undefined

The selected system does not cross 0 dB, so no phase-margin crossover exists.

[Show details] [Change signal]
```

### Layout persistence

Use `QSettings` to persist:

- Window geometry
- Current workspace
- Dock visibility and positions
- Splitter sizes
- Selected pane layout
- Last-used solver settings
- Recent sessions
- Optional panel visibility

Restore layout on startup, but provide a reliable reset action when a saved layout becomes unusable.

### Accessibility and usability requirements

- Keyboard navigation for all major actions.
- Tooltips for icon-only buttons.
- Meaningful accessible names for controls.
- No emoji-only labels.
- Sufficient contrast for statuses, warnings, and plot annotations.
- Focus order that follows the visual order.
- Do not encode important information only through color.
- Ensure the application remains usable without a mouse for common analysis and simulation tasks.


### Out of scope

This plan does not require:

- Rewriting the numerical/control engine.
- Replacing pyqtgraph.
- Adding a custom theme solely for visual novelty.
- Building a ribbon interface.
- Adding MATLAB `.m` parsing.
- Removing or hiding advanced functionality.
- Replacing native Qt behavior where it is already reliable.

The goal is a clearer, more professional, more responsive interface around the existing capabilities.

---

### Implementation status

One line per phase of the plan (the phase descriptions themselves are in git history).

| Phase | State | Notes |
|---|---|---|
| UI-1 — Make it fit | **done** | Simulink toolbar is a `QToolBar` with overflow. Window minimum 2038×643 → 840×685; the app resizes to 1280×720. Regression test asserts the budget and that no single panel dictates the window width. |
| UI-2 — Context bar and model panel | **done** | `ui/context_bar.py`: factored transfer functions, internal-stability badge, PM/GM/ωc. Diagram and block editor moved to a dock behind Ctrl+\. Analysis area is 99 % of the width at 1280 px. |
| UI-3 — Workspaces and persistence | **done** | `ui/workspace.py`: Analyse / Model / Console on a rail, Ctrl+1/2/3. `QStackedWidget`, so switching preserves live state. `QSettings` on close; View ▸ Reset layout. The console and figures stopped being hidden docks and became the Console workspace. |
| UI-4 — Analysis pane grid | **done** | `ui/panes.py`: 1 / 1×2 / 2×2, fourteen pane kinds. Plot panes *are* `LTIViewer` in compact mode, so the viewer is the multi-system form of the same renderer. Root locus added to `core/viewer.py` as a response kind. The classic tabs remain beside the grid. |
| UI-5 — Dockable applications | **done** | LTI Viewer, Control System Designer and PID Tuner are tabbed docks in Analyse. Opening one from the console navigates to the workspace its edits land in. One top-level window with all three open. |
| UI-6 — Simulink ergonomics | **done** | Click-click wiring fixed; `ui/sim/inspector.py` replaces the modal parameter dialog; port hit areas widened without changing the drawn mark; a standing wiring hint; rubber-band selection; align and distribute as one undo step. Wire routing still draws straight lines. |
| UI-7 — Modern Control regrouping | **done** | The five views renamed to the plan's vocabulary (Model / Structure / Design / Estimation / Discrete), each with a tooltip and accessible name saying what it is for. Control columns scroll instead of dictating width. |
| UI-8 — Visual polish and hardening | **done** | Emoji gone from every button and tab label, enforced by a test. `ui/design.py` primitives used by all new surfaces. Tested at 1280×720, 1366×768 and 1920×1080. Bundled icon set added 2026-10-20 (`ui/iconset.py`, 53 SVGs in the theme's ink, app icon on the window and the exe): on the rail, the Model toolbar, the script and live-script run controls, the figure controls and the pane picker. The six classic analysis tabs were retrofitted onto the design system on 2026-11-29 (part 6). |

#### Where it ended up

```
MainWindow.minimumSizeHint()   2038 × 643   →   920 × 344
SimTab minimum width                 1602   →       152
Top-level windows with every app open   7   →         1
Analysis area at 1280 px               —    →       99 %
Tests                                 598   →       674
```

#### Things found while implementing

**Qt flattens a `str`-mixin enum through `QVariant`.** `QComboBox.currentData()` returns a
plain `str` that compares and hashes equal to the member, so every dict lookup keeps working
and the only symptom is `.value` raising somewhere else entirely. It bit the LTI Viewer's
response picker and then the pane's source picker; both now rebuild the member from the
combo's text.

**A non-proper closed loop has no time response.** Closing the unity-feedback loop around the
course's non-minimum-phase plant `(1−s)/(1+s)` gives `T = (1−s)/2` — more zeros than poles, no
state-space realisation, no step response. It is reachable from the Presets menu, and it used
to surface as a raw `ValueError` in an error banner. It is a property of the system, not a
failure to compute, so `core/viewer.py` now says so and the pane shows an empty state with the
reason.

**Word-wrapped help text is taller the narrower it gets.** The classic analysis tabs fit at
1400 px and then wanted 748 px of window height at 1280 px, because their control columns wrap.
A height-for-width effect, not a fixed size, and invisible to any check that measures at one
width only. They are scrolled now, so a secondary view cannot set the application's minimum.

**A test that shares a window has to put it back.** The resolution tests measure minimum sizes,
so a pane another test left showing the Modern tab, or an app dock left open, changes the next
test's answer. The reset fixture now restores the workspace, the view, the pane layout *and*
the pane kinds.

---

## 4. The roadmap's finished work, Phases 0 to 6 (from 2026-10-27)

The roadmap was written 2026-10-27 from four audits of the code (MATLAB language,
Simulink, toolboxes, workflow/interop), each gap checked against the source. This was
its view of Evans then:

**Where Evans stands.** It is a credible free tool for control courses and small control
design work: python-control models with MATLAB names, `sisotool`/`pidtuner`/`ltiview`,
exact block algebra, a solver with stiff methods and zero-crossings, `.mlx` opening and
LaTeX reports. It is not yet a general MATLAB replacement. An ordinary engineer's script
usually stops at "Unrecognized function or variable" within a few lines, a colleague's
Simulink model cannot be opened, and logged data in a CSV with a header cannot be loaded.

**The order below follows what a normal user hits first.** Most of Phases 1–3 is wrapping
numpy, scipy and sympy, which Evans already ships, with MATLAB's argument order, so
it is cheap. Phases 6 and 7 are expensive, and the scope decision in 7 comes before any
of that work starts.

Each item below is as it was ticked, with its notes. Where a note says part was not
built, that part is a `[ ]` item in the roadmap.

### Phase 0: Silent wrong answers (core done 2026-10-27; closed 2026-11-29, nothing open)

These gave a wrong value without any error, the failure the v2 plan's Part 5 (part 2 above) ranks worst.
Tests: `tests/golden/test_confident_liars.py`, last section.

- [x] `{1,'a';2,'b'}` was 1×4, and `c{2,1}` read `c{1}`. `Cell` now has a shape, stored
      column by column. Indexing with one or two subscripts, growing, `[a; b]`, `'`,
      `for` over columns, `cell(n)` (n×n), `num2cell` and `fieldnames` (a column) all
      follow it.
- [x] `struct('a',{1,2})` was 1×1 and is now a 1×2 struct array. `{{…}}` stores the
      cell itself.
- [x] `error('my:id','boom %d',3)` used the identifier as the message and lost the
      identifier. `e.identifier` is kept, and `rethrow`, `throw` and `MException`
      were added.
- [x] `persistent` crashed with a Python `UnboundLocalError`, and `global` was
      dropped. Both work now, `global` across function files and the workspace.
- [x] Cells and structs were shared, not copied: after `b = c; b{1} = 5`, `c{1}`
      was 5 too, and the same happened with `t = s; t.a = 9`. `assign` now copies
      each level it writes to.

- [x] Struct arrays are always rows: `struct('a',{1;2})` is 1×2, not 2×1. **S**
      *Done 2026-10-28:* `StructArray` has a shape like `Cell`'s; indexing,
      growing, `'`, `[s; t]` and `for` follow it.
- [x] A `for` loop whose variable is a `global` does not write it back. **S**
      *Done:* a global or persistent loop variable is written each time round.
- [x] `clear all`, `clear global` and `clear functions` do not reset globals or
      persistents. **S** *Done:* MATLAB's rules; plain `clear` keeps a global's
      value and drops only the workspace's link.
- [x] `numel("hello")` is 5 and should be 1 (string arrays, Phase 4). **S–M**
      *Done 2026-11-09 with Phase 4's string arrays: `"…"` is its own type.*
- [x] Writing one element of a cell, struct or array copies it, so growing one in a
      loop is quadratic. `c{end+1} = k` for 10⁴ elements takes about 3.5 s, against
      about 0.5 s before cells were copied; numeric arrays already behaved this way.
      Copy only when the value is shared, for example by marking it at `b = c` and at
      function calls. **M** *Done 2026-11-03 for cells and structs (0.09 s):*
      `share()` in the runtime marks a value, deeply, wherever a second
      reference can appear: every plain store (so `b = c`, `d = c{1}` and a
      builtin's result are all covered), parameters, loop variables, lambda
      captures, `ans`, values put into a container, and everything a Python
      chunk leaves in the workspace. Translated writes pass `owned=True` and
      write an unmarked level in place; library callers still always copy.
      Writing the marked tests turned up a second liar: anonymous functions
      read their variables when called. They now capture them when made.
- [x] The same for numeric arrays: `a(k) = v` copies the array, about 0.4 s for
      10⁴ writes and quadratic past that. **M** An ndarray cannot carry the
      mark, and NumPy views share memory (`b = a(:)` may be a view), so
      in-place writes need their own tracking and tests.
      *Done 2026-11-11:* the runtime keeps a registry, `_OWNED`, of the
      arrays a translated write may change in place: weak references keyed
      by the memory's owner (a view's `.base`), and only arrays `assign`
      has just made itself (the first write's copy, a grown array) are
      entered. `share()` drops the owner of every array it meets, view or
      not, so every place a cell already got marked covers arrays too; a call
      to a library function outside a short list of arithmetic ones, or to
      any Python callable, drops them all, and so do the start and end of
      each console chunk and every turn the event loop gets (poll, pause).
      Dropping only costs one copy. A level of a container that had to be
      copied is no longer written in place below it, and a property with a
      `set.` method never is. Scalar writes into an owned double array take a
      short route (`_poke`). Fill of `zeros(1,n)` by `a(k) = k^2`, this
      machine, before → after: 10³ 0.11 → 0.02 s, 10⁴ 1.25 → 0.24 s,
      10⁵ 16.5 → 1.9 s (a bare loop of 10⁵ is 1.3 s); `A(i,j)` over a
      316×316 matrix 25.9 → 2.6 s. Tests: `tests/golden/test_array_writes.py`.
      *Left:* growing (`a(end+1) = v`) still reallocates each time;
      a fill loop that passes the array to a MATLAB function or a library
      function off the list copies once per call (correct, quadratic again);
      a thread reading the workspace while a loop runs could see writes land.
- [x] **`ode45` events, mass matrices and Jacobians (2026-11-29)** (found writing the
      help pages, 2026-11-24; tests at the end of `tests/golden/test_confident_liars.py`).
      `odeset('Events', @ev)` with `[value, isterminal, direction] = ev(t, y)` now
      works in `ode45`, `ode23`, `ode15s` and `ode23s`: `[t, y, te, ye, ie]` return the
      events in time order (columns), a terminal event ends `t`/`y` at the event point
      (also with a longer `tspan`), `direction` filters, and `sol = ode45(...)` gains
      `xe`, `ye`, `ie`. `Mass` (constant, `M(t)` with `'StateDependence', 'none'`, or
      `M(t, y)`) solves `M y' = f`; a singular `M` stops with an error that Evans does
      not solve DAEs. `Jacobian` (matrix or handle) goes to the stiff solvers
      (`ode15s`, `ode23s`) and is ignored by `ode45`/`ode23`, as in MATLAB. Other
      unsupported fields still print the warning. `ode113` and `ode23t` still do not
      exist. Cause of the old behaviour: `_ode` read four options and warned on the rest.
- [x] **Array writes, what was left (2026-11-29)** (tests at the end of
      `tests/golden/test_array_writes.py`). *Growth:* `a(end+1) = v`, `a(n) = v`
      past the end and `a(1, n) = v` on an owned row or column keep the vector in
      a buffer with spare room (it doubles when full) and hold a view of the first
      `n` elements (`_grow` in `matlab_runtime.py`), so growing is a write, not a
      copy. The buffer is registered as owned like any array a write makes, so
      `share()` and every other drop of ownership cover it: a copy `b = a`, a cell
      or struct holding `a`, a capture and a slice never see later growth (the
      next write copies the view to an exact-size array). The new elements are
      zeroed, not read from stale memory. Growing 20 000 elements: about 1.1 s
      before, 0.36 s after (a bare loop of that length is 0.07 s); 80 000 elements
      1.6 s. Cells already grew in amortised time (a Python list). Only a value of
      the vector's own class goes this way (a double into a double or complex
      vector, an `int8` into an `int8` one, a logical, a single); anything else
      (class changes, ranges, matrices) takes the general route. *Library calls:*
      `reshape`, the flips, `circshift`, `repmat`, `sort`, `find`, `diff`, `var`,
      `std`, `median`, `inv`, `det`, `polyval`, `conv`, `interp1`, `cat` and about
      forty more pure functions joined `_KEEPS_NOTHING`, so a fill loop that calls
      them no longer copies the array at every write; they keep nothing they are
      given and read no workspace (a result that is a view is dropped from
      ownership where it is stored, by `share()`). A call to a MATLAB (user)
      function still copied once per call (done the same day, see the next entry).
      *Threads:* nothing
      reads the workspace from another thread. The only threads in `evans.ui` are
      the assistant's request (it gets a context built on the UI thread before
      it starts), the report and live-preview builds (they compile a file already
      written) and the completion list (it reads the `f_*` method names, not the
      workspace); the interpreter itself runs on the UI thread, and every turn
      the event loop gets while a loop runs (poll, pause) already drops the owned
      arrays. So the readers that exist (workspace pane, plots, debugger) see the
      arrays between statements; no lock or snapshot is needed. **M**
- [x] **Array writes, the last parts (2026-11-29)** (tests at the end of
      `tests/golden/test_array_writes.py`). *Rows and columns:* `A(end+1, :) = r`
      on an owned matrix keeps the matrix in a C-ordered buffer with spare rows
      and holds a view of the first `m` (`_grow_matrix` in `matlab_runtime.py`);
      `A(:, end+1) = c` does the same in a Fortran-ordered buffer with spare
      columns, which cost nothing extra to build, so both are done. The buffer is
      owned like any array a write makes, so a copy, a cell, a struct, a slice, a
      transpose or a capture never sees later growth (the next write copies the
      view). Only a row (column) of the matrix's own class with one element per
      column (row), or a scalar, goes this way; a class change, a size mismatch
      (still an error) and the first append to `[]` take the general route. New
      rows are zeroed, not stale memory. A column grown by `a(k, 1)` past the end
      joined `_grow`. Appending 1x10 rows: 8000 rows 0.9 s and 32 000 rows 14 s
      before (a copy of the whole matrix each time), 0.23 s and 1.0 s after; the
      same for columns (15.4 s to 1.1 s at 32 000) and `a(k, 1)` (3.7 s to 0.7 s).
      *Char vectors:* **won't fix the amortisation, because** a char vector is a
      Python `str` everywhere in the runtime (every library function, `==`,
      indexing, printing), so a list-backed buffer would need a `str` subclass or
      a new value type that all of that code must accept: a large change for a
      loop MATLAB users mostly write as `[s, 'x']` or `sprintf`. What was cheap
      was the constant: `s(end+1) = 'c'` rebuilt the character codes in Python
      loops (8000 appends took 8.4 s); it is now a plain string append (0.12 s
      for 8000, 1.2 s for 80 000: still a copy of the string per append, in C, so
      quadratic only in memcpy). *User functions:* a call no longer copies the
      caller's array when the function only reads its parameter. The translator
      marked every parameter shared at entry (the caller holds it too); now it
      records which names the body writes into (`x(k) = v`, `x.f = v`,
      `[x{:}] = …`; `_written` in `matlab.py`) and keeps the mark only for
      those, for a function with nested functions (they share the scope) and for
      a name declared `global` or `persistent`. A parameter that is only read or
      rebound needs no mark: whatever could keep it (a plain store, a container,
      a capture, a return) marks it itself with `share()`, a call to a library
      function or Python callable clears the whole registry, and `eval` cannot
      set a function's variables in Evans. A fill loop `a(k) = f(a, k)` over a
      10^6 array: 0.94 s for 300 calls when the function writes its parameter
      (the old behaviour), 0.05 s when it only reads it. Tests cover a callee that
      writes, returns, stores in a cell, struct, capture, global or persistent,
      passes on to another function, or has a nested writer, for arrays, cells
      and structs. No bug found. Phase 0 has nothing open and left the roadmap.
- [x] **`varargout` in a function file fails**: `function varargout = f()` with
      `varargout{1} = …` gives "Too many output arguments" for `[a, b] = f()`.
      Found 2026-11-11 while checking the site's claims. **S–M** *Done 2026-11-11:
      varargout's elements are returned after the named outputs, `[c{k}] = f()`
      asks for as many outputs as `c{k}` names, and anonymous functions pass
      nargout on. Left: a cs-list mixed with other targets, `[a, c{:}] = f()`.*
- [x] **`true(n)`, `false(m,n)` fail** with "Index exceeds the number of array
      elements": the name resolves to the constant, which is then indexed.
      `logical(zeros(...))` works meanwhile. Found 2026-11-11 during the array-writes
      work; it predates it. **S** *Done 2026-11-11: `true`/`false` are functions
      now, scalar with no arguments.*
- [x] Search the rest of the language for more of these, with a probe script of MATLAB
      lines run against known MATLAB answers. **M** *Done as the Phase 6 reference
      corpus (2026-11-14): it found 32 silent wrong answers, all fixed 2026-11-18 (see
      Phase 6 below). Its other findings are open in the roadmap, Phase 6.*

- [x] **A struct array's field is a comma-separated list** (found 2026-11-23 while
      checking `who`): `{s.a}` of a 1x2 struct array was a 1x1 cell holding a tuple,
      `[s.a]` of text failed, and `f(s.a)` got one argument. `_spread` now splices
      `s.a` (`Runtime.field_list`); test in `tests/golden/test_confident_liars.py`.
- [x] **A cs-list beside other targets,** `[a, c{:}] = f()` and `[d{:}, b] = f()`:
      the list takes as many outputs as it names, counted when the statement runs
      (`Emitter._assign_mixed`, `Runtime.list_part`). Done 2026-11-24; test in
      `tests/golden/test_confident_liars.py`.
- [x] `who` and `whos` inside a function list the function's variables. *Found
      working on 2026-11-23 (`_caller_scope`); the roadmap item was stale.*
- [x] **Silent wrong answers found while writing help pages** (2026-11-24), fixed
      2026-11-27, tests in `tests/golden/test_confident_liars.py`, last section; the
      pages are revised. `load` keeps `int*`, `uint*` and `logical` (scipy's
      `loadmat(mat_dtype=True)`; `_from_mat` no longer casts to double).
      `trapz(X, A, 2)` is a column, `trapz(A, dim)` and `trapz(5)` work (they
      crashed), and a vector `X` of the wrong length is an error. `all` and `any`
      of a matrix work down the columns (`_logical_reduce`), and `all('')` is 1.
      `interp1` rejects repeated sample points. `fminsearch`, `fzero` and
      `fminbnd` reject a function that returns more than one value
      (`_objective_value`). `findpeaks` rejects a matrix and an unknown option.
      `ode45` and the other solvers warn about each `odeset` option they ignore.
      `nan` and `inf` are functions taking sizes, `'single'` and `'like'`.
      Left open in the roadmap: `ode45` events, and a variable cleared in the same
      script (a translator crash, Phase 4).
- [x] **`fzero`'s outputs and `struct2table`** (the last two of that batch), fixed
      2026-11-27 on a side branch, merged for 0.30.5; tests in
      `tests/golden/test_help_page_bugs.py`. `fzero` follows MATLAB's algorithm
      step for step: `TolX` and `Display` are honoured, `exitflag` is 1, -3, -4,
      -5 or -6 (a failed search returns `NaN` with a message), and `output` has
      `intervaliterations`, `iterations`, `funcCount`, `algorithm` and `message`;
      `OutputFcn`, `PlotFcns` and `FunValCheck` are not supported. `struct2table`
      builds a `ColumnTable` (in `lib_tables.py`) with `'AsArray'` and
      `'RowNames'`; the legacy `Table` class is only the common base now. Also
      fixed there: `x^2` overflowing gives `Inf`, and a table column of arrays
      displays.

- [x] **`clear` inside a function** (found 2026-11-28): it did nothing to the
      function's variables and deleted the caller's base-workspace variables of the
      same name. Fixed 2026-11-28: in a function, `clear` deletes the function's own
      Python locals (`_Emitter._clear_in_function` in `matlab.py`), asking
      `Runtime.clear_in_function` which names it covers (bare, `all`, wildcards,
      `-regexp`, `clearvars -except`); a name it may clear is read through the
      runtime, as in scripts. Tests in `tests/golden/test_confident_liars.py`.
- [x] **An output a function never assigns came back as `[]`** (found 2026-11-28):
      `function r = f() end` and `r = f()` gave `r = []`. Fixed 2026-11-28:
      `Runtime.outputs` and `Runtime.outputs_var` get the output names and stop with
      MATLAB's "Output argument "r" (and possibly others) not assigned a value in the
      execution with "f" function." for a requested output still `None`; with
      `nargout` 0 an unset first output is fine. Covers subfunctions, `varargout`'s
      named outputs, `clear` of an output and class methods (named `Class/method`).
- [x] **Found on the way, 2026-11-28:** arithmetic on a char worked on the text,
      not its codes: `'abc' * 2` was `'abcabc'` and `'ab' + 'cd'` was `'abcd'`
      (now `[194 196 198]` and `[196 198]`; `_char_operand` in `_typed_binary` and
      `uminus`). `char({'a', 'bcd'})` and `char(['ab'; 'cd'])` printed the value's
      display text as one row; `char` now builds a padded char matrix from texts,
      cells and char matrices, and `char(a, b)` works. `fliplr({1, 'x'})` gave a
      number array; `fliplr`, `flipud` and `flip` keep a char, cell or struct array.
      `[s, t]` of two structs gave a cell, not a struct array: `StructArray.from_grid`
      was `Cell`'s classmethod bound to `Cell`. Struct concatenation also skips `[]`
      (`s = []; s = [s, t]`) and refuses mismatched field names as MATLAB does.
- [x] **`x = s.a` of a struct array stored a Python tuple** (found 2026-11-28):
      `s = struct('a', {1, 2}); x = s.a` gave `x = (1, 2)`, and an empty struct array
      `x = ()`. Fixed 2026-11-29: a plain `x = s.a` or `x = c{:}` keeps the first
      value of the list (`Runtime.first_of_list`, emitted by `Emitter._assign` for a
      field or brace right side), and stops with MATLAB's "Insufficient number of
      outputs from right hand side of equal sign to satisfy assignment." when the list
      is empty. `[s.a]`, `{s.a}`, `f(s.a)` and `[a, b] = s.a` still expand. Test in
      `tests/golden/test_confident_liars.py`, last section. There is no help page for
      `struct`, so none was revised.
- [x] **`bode`'s magnitude and phase were 1×N, not 1×1×N** (corpus probes 420 and
      421): fixed 2026-11-29. `[mag, ph] = bode(G, w)` is now `ny×nu×N` (`1×1×N` for
      a SISO model), as `freqresp` is; `nyquist`'s `re` and `im` the same, and
      `nichols` with outputs, which used to fail with "Too many output arguments",
      returns `[mag, phase, w]` in the same shape. `sigma` is not in Evans, so it
      has nothing to fix. A scalar `w` (`bode(G, 2)`) crashed with a Python
      `TypeError`; it is one frequency now. Probes 420 and 421 are off the checker's
      `KNOWN` list. Pages `bode`, `nyquist` and `nichols` are revised.
- [x] **`string` of a datetime was a char and ignored its format** (found by the
      corpus checker, 2026-11-28): fixed 2026-11-29. `string(d)` is a string and
      `string(d, fmt)` and `char(d, fmt)` print in `fmt` (`'yyyy-MM-dd'`);
      durations take the same, in `_Vec` (`lib_dates.py`). Test in
      `tests/golden/test_confident_liars.py`; pages `string` and `datetime` revised.
- [x] **`char(d)` of a datetime or duration array was a cell** (found 2026-11-29): fixed
      2026-11-29. It is a char matrix, one row per element padded with blanks, as
      `char` of a cell is (`_Vec.ml_char` in `lib_dates.py`; `cellstr` still gives the
      cell). `string(d)` of an array was already a string array of the same size.
      Test at the end of `tests/golden/test_confident_liars.py`; page `string` revised.
- [x] **A char 0 vanishes when indexed** (found 2026-11-29 while testing growth): fixed
      2026-11-29. `t = 'ab'; t(5) = 'e'; t(3)` gave `''` where MATLAB gives `char(0)`.
      Indexing a char vector went through a `<U1` NumPy array, which strips NULs; it now
      indexes the positions and takes the characters from the string. Test at the end
      of `tests/golden/test_confident_liars.py`.
- [x] **A numeric empty with a size was dropped when joined** (found 2026-11-29): fixed
      2026-11-29. `[zeros(2, 0), 1]` answered `1`; the numeric branch of
      `Runtime.concat` skipped every empty block, not only 0×0 (`_is_0x0`). Now row and
      column counts must agree, `[zeros(2, 0), ones(2, 1)]` is 2×1 and `[zeros(0, 3); 1]`
      stops. `[]` still vanishes. Test at the end of `tests/golden/test_confident_liars.py`.
- [x] **A 1×0 numeric empty was a 0×0** (found 2026-11-29 fixing the sized-empty join):
      fixed 2026-11-29. `[zeros(1, 0); 5]` answered `5` (MATLAB stops). A numeric row
      is a 1-D array and a 1-D empty read as 0×0. `_normalise` and `_normalise_row` now
      keep a 1×0 as a 2-D array, so `zeros/ones/nan/rand/eye/true/repmat/reshape(1, 0)`
      and `x(1, [])` are 1×0; a row picked by a mask (`x(x > 9)`) and `find` on a row
      with no hit are 1×0 too. `x([])` and `find` of a scalar stay 0×0, as in MATLAB.
      `cat_arrays` (the N-D path) now skips only 0×0 as well. Tests at the end of
      `tests/golden/test_confident_liars.py`.

### Phase 1: Everyday data work at the console (core done 2026-10-28)

Needed for any "process my logged data" job, whether coursework, a hobby project or test
data at work. All of it is in numpy and scipy already.

The functions live in `src/evans/console/lib_*.py`, one mixin of `_Library` per group
below, with tests in `tests/golden/test_lib_*.py`. *`fitlm` came with Phase 4's `table`. Every
command has had a help page since 2026-11-03 (`interp`, which only refuses, aside).*

**File I/O** **M**
- [x] `readmatrix`, `writematrix`, `csvread`, `csvwrite`, `dlmread`, with a header row
      skipped.
      *Also `dlmwrite`.*
- [x] `readtable` and `writetable` with column names, together with a real `table`
      (see Phase 4). Pandas is excluded from the bundle, so it is built on numpy.
      *A small column table, not Phase 4's:* `T.col`, `T(rows, vars)`,
      `Properties.VariableNames`, `height`/`width`, `table(x, y)` named after
      its arguments, `array2table`/`table2array`. No `T{…}`, assignment into
      a table, `sortrows` or `join` yet.
- [x] `fopen`, `fclose`, `fgetl`, `fgets`, `fprintf(fid, …)` to a file, `fscanf`,
      `textscan`, `fread`, `fwrite`.
      *Also `feof`, `frewind`, `ftell`, `fseek`. `cd` lasts one run, as before.*
- [x] `jsondecode` and `jsonencode`.
- [x] `xlsread`/`readtable` on `.xlsx`. This needs openpyxl, a new dependency, so
      decide first. **M** *Done 2026-11-03, openpyxl added:* `readmatrix`,
      `readtable`, `writematrix`, `writetable` with `'Sheet'` and `'Range'`;
      `xlsread`, `xlswrite`, `sheetnames`. A sheet is read into the same text
      grid a CSV is split into, so header detection is shared. `.xls` and
      `.ods` are refused by name.

**Statistics and linear algebra** **S**
- [x] `var`, `mode`, `cov`, `corrcoef`, `prctile`, `quantile`, `skewness`,
      `kurtosis`, `movmean`, `movmedian`, `smoothdata`, `detrend`.
- [x] `normpdf`, `normcdf`, `norminv`, `ttest`, `regress`. `fitlm` with its summary
      table is **M**. *`fitlm` done with Phase 4's `table`.*
- [x] `svd`, `qr`, `lu`, `chol`, `pinv`, `null`, `orth`, `expm`, `logm`, `sqrtm`,
      `cross`, `dot`, `cond`, `trace`, `triu`, `tril`, `circshift`, `sub2ind`,
      `ind2sub`. *`trace` existed already.* `rng` seeds the generator `rand`
      and `randn` use; the streams are not MATLAB's.
- [x] `randi`, `randperm`, `rng`.

**Strings** **M**
- [x] `strsplit`, `strjoin`, `strtrim`, `strrep`, `regexp`, `regexprep`, `contains`,
      `startsWith`, `endsWith`, `split`, `join`, `upper`, `lower`, `pad`.
      *Also `regexpi`, `strfind`, `strncmp(i)`, `blanks`, `deblank`, `isspace`,
      `isletter`, `isstrprop`. `split` returns a column cell, as Evans has no
      string arrays.*
- [x] `sprintf` and `num2str` over cell arrays. Decide how far `"…"` string arrays go
      beyond `char` (Phase 4). *As in MATLAB, `sprintf('%s,', c{:})` works and
      `sprintf('%s', c)` and `num2str(c)` refuse the cell. `"…"` stays char
      until Phase 4.*

**Cells and structs** **S**
- [x] `cellfun` and `arrayfun` (with `'UniformOutput', false`), `cell2mat`,
      `struct2cell`, `cell2struct`, `rmfield`, `orderfields`, `isequal`,
      `ismember` on cells of text. *Also `isequaln`, `iscellstr`, `getfield`,
      `setfield`, `deal`, and `isfield` with a cell of names. `'ErrorHandler'`
      is refused. An anonymous function still returns one output, so
      `[a, b] = cellfun(@(x) max(x), c)` needs a function file.*

**Signal processing for measured data** **M**
- [x] `filtfilt`, `fir1`, `fir2`, `designfilt` (the common forms), `pwelch`,
      `periodogram`, `spectrogram`, `resample`, `decimate`, `interp`, `xcorr`,
      `impz`, `grpdelay`. *`designfilt` covers the Butterworth IIR and window
      FIR forms and works with `filtfilt(d, x)`, `filter(d, x)`, `freqz(d)`,
      `impz(d)` and `grpdelay(d)`.*
- [x] Windows: `hann`, `hamming`, `blackman`, `kaiser`, `window`.
      *Also `hanning`, `rectwin`, `triang`, `bartlett`.*
- [x] Start from the `_iir`/`freqz` code in `matlab_runtime.py`.

**Fitting, optimisation, integration** **S–M**
- [x] `lsqcurvefit`, `lsqnonlin` (on `scipy.optimize.least_squares`), `fsolve`,
      `fminunc`, `fmincon` (on `minimize`), `linprog`, `intlinprog` (`milp`),
      `quadprog`. *Also `optimoptions`. `fmincon` uses SQP, not MATLAB's
      interior-point: the same local minimum on well-posed problems.*
- [x] `integral`, `integral2`, `quadgk`, `polyder`, `polyint`, `spline` and `pchip`
      as functions, `interp2`, `griddata`. *Also `ppval`.*
- [x] `fit` with the common `fittype` names (poly1…poly9, exp1, exp2, power1, sin1).
      A `cftool` GUI is **L** and waits. *Also `coeffvalues`, `coeffnames`,
      `confint`; custom equations are refused.*

**Workspace and system helpers** **S**
- [x] `who`, `whos`, `which`, `exist` with a type, `dir`, `ls`, `delete`, `copyfile`,
      `movefile`, `mkdir`, `system`, `getenv`. *Also `rmdir`, `setenv`,
      `computer`, `ispc`/`isunix`/`ismac`. `who` inside a function lists the
      workspace, not the function's variables.*
- [x] `clock`, `now`, `datestr`, `datetime` (Phase 4), `pause` that honours Stop.
      *Also `datenum`, `datevec`, `date`. `datetime` came with Phase 4
      (`console/lib_dates.py`).*
- [x] `dec2bin`, `bin2dec`, `dec2hex`, `factorial`, `nchoosek`, `primes`, `isprime`,
      `gcd`, `lcm`, `erf`, `gamma`, `beta`. *Also `hex2dec`, `dec2base`,
      `base2dec`, `erfc`, `erfinv`, `erfcinv`, `gammaln`, `betaln`, `nthroot`.*

- [x] Several outputs from an anonymous function, so `[a, b] = cellfun(@(x) max(x), c)`
      works without a function file. **S–M** *Done with Phase 0's `varargout` work
      (2026-11-11: anonymous functions pass nargout on); found working in the
      2026-11-19 documentation audit.*

### Phase 2: Simulink for daily use (core done 2026-10-30)

The engine was ahead of the editor and of its links to the console. Tests:
`tests/golden/test_sim_workspace.py`, `test_sim_library.py` and
`test_sim_editing.py`.

- [x] **Block parameters take workspace expressions.** `Kp`, `2*pi*f` and `[1 2 3]`
      instead of a `QDoubleSpinBox` (`ui/sim/params.py`), evaluated in the console
      workspace at compile time, with a clear error naming the block and the
      parameter. This opens model variables and parameter sweeps. **M**
      *`sim/workspace.py`. The block keeps the text (saved as written) and runs
      on a stand-in until compile; a constant expression is evaluated at once
      so the canvas has its value. The Model tab evaluates on the GUI thread
      and hands the solver a compiled copy. Integer parameters (port counts,
      indices) stay numbers.*
- [x] **To Workspace output reaches the console.** `SimResult.workspace` is filled
      but dropped in `ui/sim/sim_tab.py` `_on_finished`. Add a From Workspace block
      too. **S** *A run on the Model tab leaves `out` in the workspace, as
      Simulink's single-output default does. To Workspace has Simulink's three
      save formats (Timeseries by default; `plot` draws one). From Workspace
      reads `[t, u]`, a struct with `time`/`signals.values`, or a timeseries.*
- [x] **`sim`, `open_system`, `load_system`, `set_param`, `get_param` in MATLAB
      syntax,** returning a `SimulationOutput`-like struct (`out.tout`, `out.yout`,
      logged signals). **M** *`console/lib_sim.py`, with `new_system`,
      `save_system`, `close_system`, `add_block`, `delete_block`, `add_line`,
      `delete_line`, `find_system` and `gcs` too. A top-level Outport is now
      allowed and is a column of `yout`. The run settings moved from the
      toolbar into the model (`StopTime`, `Solver`, `MaxStep`, `RelTol`,
      `AbsTol`, saved in the `.fmdl`); a model takes its file's name. `sim`
      given a model object still returns the Python result.*
- [x] **A Fcn / MATLAB Function block** whose body is a MATLAB expression or a
      function, run through the same translator. Watch the per-step cost. **M**
      *`sim/blocks/user.py`: translated once, about half a second for a 10 s
      run with both blocks. Workspace variables are read at compile time.
      `persistent` gives no memory (it updates at every solver stage).*
- [x] **Logic blocks:** Relational Operator, Logical Operator, Compare To Constant,
      Compare To Zero, Bitwise Operator. **S** *The comparisons latch and
      declare zero crossings, so a switch lands on the instant.*
- [x] **Missing common blocks:** Memory, Discrete-Time Integrator, Discrete FIR/Filter,
      Repeating Sequence, Signal Builder, Counter, Data Store Read/Write, XY Graph,
      2-D Lookup Table, Prelookup. **M** *Memory needs its sample time stated
      (Simulink's inherits). Signal Builder takes typed points, not a graph
      editor. Counter is Counter Limited. Prelookup comes with an
      Interpolation (Prelookup) block. Data stores are wired through at
      compile time, one writer per store, so a read feeding its own write is
      reported as an algebraic loop.*
- [x] **Conditionally executed subsystems:** enabled, triggered, If/Switch Case
      action, and an Integrator reset port. **M–L** *`sim/blocks/conditional.py`.
      Flattening adds a hidden gate on the control input and a hold on each
      output; the solver freezes a closed gate's members and lets gates and
      the Integrator's reset act at events, sample hits and fixed steps
      (`fire`). States held or reset on enabling; outputs held or reset while
      disabled. A triggered subsystem refuses continuous states, as Simulink
      does. One control port per subsystem (no enabled-and-triggered).*
- [x] **Goto/From.** Buses were cut on purpose; reconsider them after Goto/From. **M**
      *Local and global tags, dissolved into wires at compile time. Buses are
      still not reconsidered.*
- [x] **Diagram editing:** rotate and flip, text annotations, signal labels on wires,
      Create Subsystem from Selection, draggable wire bends. **M** *From the
      canvas's context menu; each is one undo step. Routes follow the port
      directions, so a flipped feedback block wires cleanly. Grouping is
      `sim/edit.py`, one Inport per entering signal.*
- [x] **Export:** the diagram to SVG/PNG/PDF and to the printer, and scope data to CSV
      and `.mat`. **S** *Export menu and the canvas's context menu; the
      scope's Export… button.*
- [x] **Compare runs:** overlay the last N runs in a scope (deferred in the v2 plan's Part 6).
      **M** *The last five are kept; "Compare with earlier runs" draws up to
      five, dashed and fading. The ticked channels survive a rerun. An XY
      Graph block gets its own view in the scope.*
- [x] **Sample models:** a few `.fmdl` files from the courses (DC motor, cruise control,
      inverted pendulum, PID loop with saturation), reachable from File ▸ Examples.
      There are none in the repo now. **S** *`src/evans/examples/`, rebuilt by
      `tools/build_examples.py`. The PID example builds its anti-windup loop
      from blocks: see the PID limit below.*
- [x] **Ungroup / Expand Subsystem**, the inverse of Create Subsystem. **S**
      *Done: `sim/edit.ungroup_subsystem`, right-click > Expand subsystem, one
      undo step. Inner blocks keep their place and names (suffixed on a clash);
      nested subsystems stay intact. Conditional subsystems are refused with a
      message, since the Enable/Trigger/Action condition has no home in the
      parent.*
- [x] **Snap blocks by port alignment.** Dragging a block snaps to other blocks' edges
      and centres today (`guides_changed` in `ui/sim/items.py`, drawn by the canvas's
      guides). Add snapping of a port to the port it will be wired to: while
      dragging, line up a block's output or input with the matching input or
      output of a neighbour (and of a connected block first) so the wire between
      them is one straight run, and show a guide through the two ports. Handle
      rotated and flipped blocks and several ports on one block, prefer ports
      that are already wired, and let a modifier key turn it off. **S–M**
      *Done:* `port_snap` in `ui/sim/items.py` is a pure function over
      `PortCandidate`s (wired pair, then ports of connected blocks, then any
      opposite port); it overrides edge/centre snapping per axis and draws a guide
      through the two ports. Rotated blocks align in x, Alt turns it off.
- [x] **Better block shapes.** Every block is a rectangle today (`BlockItem` in
      `ui/sim/items.py`). Some should look like what they are, as in Simulink's
      library: a triangle for Gain, a circle or rounded Sum with its signs at the
      ports, a round Product, a rounded Integrator box with 1/s, a Saturation and
      a Switch drawn with their characteristic, a Step, Ramp and Sine showing the
      waveform, a narrow bar for Mux/Demux, a flag shape for Goto/From and port
      blocks, and a distinct outline for Subsystem. The ports must stay where the
      router expects them and the hit area must follow the shape. Rotate and flip
      must work, and the shapes must read in both themes and in exports. Keep the
      rectangle as a fallback and add a "classic boxes" setting. **M** *Done:
      `ui/sim/shapes.py`, one `Shape` per type chosen by `shape_for`, the box as
      fallback; ports, sizes and routing unchanged. View ▸ Classic block boxes
      (persisted). Turned shaped blocks write their id beside the wire. A linked
      subsystem can later be `SubsystemShape(dashed=True)` or another band.*
- [x] **Scope overhaul, the finished parts** (`ui/sim/scope.py`; the rest is open in
      the roadmap):
      - **Copy straight from the plot:** Ctrl+C or a right-click menu entry copies
        the plot as an image (and the visible data as tab-separated text) to the
        clipboard, to paste into a report or a spreadsheet. **S**
        *Done: Ctrl+C and a right-click "Copy plot and data" entry copy the
        image and the visible range as tab-separated text.*
      - **Better exports:** PNG at a chosen size and DPI, SVG, and PDF/EPS through
        the matplotlib path the console figures already use, with the theme either
        as on screen or on a white page for papers; the same for XY graphs. **S–M**
        *Done: Export… adds PNG (size in inches and DPI), SVG, PDF and EPS via
        `figure_mpl`, as on screen or on white; time and XY views.*
      - **Undock:** pop a scope out into its own window (and several at once, one
        per Scope block), keep it live over the next run, and dock it back. **M**
        *Shaped 2026-11-11 (Leon's idea), and the next scope item to build:*
        - **Double-click a Scope block → its own window**, as in Simulink,
          showing only the signals wired into that block. It stays open,
          redraws on the next run, and several can be open side by side.
        - **The bottom scope becomes the "global scope"** (every logged
          signal), collapsed by default behind a **Show global scope**
          button, with its long list of signal checkboxes inside it. Whether
          it was open is remembered.
        - **Double-click on a Scope block opens the plot, not the parameters.**
          Its settings stay reachable from the inspector that shows when the
          block is selected. Other blocks keep double-click for parameters.
        - Copy (Ctrl+C), Export…, and "Compare with earlier runs" work in the
          pop-out windows too: they share the same plot widget.
        *Done: double-click a Scope block for its window (only its wired
        signals, one per block, redrawn after each run, closed with the
        model); the bottom scope is the global scope behind Show global
        scope, remembered. Docking a window back is not built: the global
        scope covers it.*
      Docking a scope into the side panel and back came later, with Phase 8's R6.
- [x] **Script pre-run for a model.** Link one or more `.m` files to an `.evx`, run
      in order when the model opens and/or before each run, so a model's
      parameters (`Kp`, `Ts`, plant matrices) are set up by the script that
      defines them, as a Simulink model's PreLoadFcn/InitFcn do. Wanted:
      - A "Model scripts" dialog on the Model tab: an ordered list of `.m` files
        (relative to the `.evx` where possible), each ticked for *on open*,
        *before every run*, or both, with move up/down and a Run now button. **M**
      - The paths and flags saved in the `.evx`; a missing file is a warning that
        names it, not a failed open. Older files without the field open with no
        scripts. **S**
      - Scripts run in the console workspace, so block parameters that name
        workspace variables see them at compile time (`sim/workspace.py`); output
        and errors go to the console with the script's name and line, and an error
        in a pre-run script stops the run and says which one. **S–M**
      - A guard against surprises: ask before running scripts from a model that was
        just opened from a file the user did not create (like MATLAB's callback
        warning), with a "trust this model" choice remembered per path. **S**
      - MATLAB-side parity: the `set_param(model, 'PreLoadFcn', …)` and
        `'InitFcn'` forms in `console/lib_sim.py`. Loading a `.slx`'s callbacks
        belongs to `.slx` import (Phase 7). **S**

      *Done 2026-11-12:* `sim/scripts.py` (Qt-free: entries, paths, run order,
      the trust rule, the callback mapping); a `scripts` field in the `.evx`,
      written only when there are any, so the format version stays 1; *Scripts…*
      on the Model tab (`ui/sim/scripts_dialog.py`). Decisions: a script that is
      missing *before a run* stops the run (on open it is a warning), since the
      run would only fail later on the variable it defines; new rows are ticked
      for both; *Run now* runs the selected rows with no trust prompt, since the
      user asked for them by name. Trusted means a model built in Evans, an
      example, a file saved from a trusted model, or one the user chose to trust;
      Save does not make a stranger's model trusted. `InitFcn`/`PreLoadFcn` take
      script names only (`'setup; gains'`), not code, and the help pages say so.
      `load_system` runs the on-open scripts and `sim` the before-run ones, with
      the same trust check when the app is there. Fixture:
      `tests/fixtures/models/model_scripts.evx`.

Found while doing this phase:

- [x] A **PID block with "Limit output" on stalls the solver** once its output reaches
      the limit (already so on `main`): the conditional integration in its
      derivative is not latched, so the step size collapses. Give the PID modes,
      as Saturation has. **S–M** *Done 2026-11-03:* latched `[clip, run]`
      modes and a third zero crossing on the error. Riding the limit is a
      true sliding mode, so it still ends in the chatter fallback (with its
      warning, as Simulink warns of consecutive zero crossings), now about
      1 s instead of 40. The output is hard-clipped, since a latched mode
      lags a step in that fallback.
- [x] A **Unit Delay fed by a continuous signal acts as a zero-order hold**: it
      outputs u(k) over [k, k+1), not u(k−1). Fed by another discrete block it
      delays correctly, because it reads that block's value before the update.
      Simulink gives u(k−1) either way. Decide the update order before changing
      it; the triggered subsystem's held outputs follow the same convention. **S–M**
      *Done 2026-11-03, Simulink's order:* blocks due at one hit update
      upstream first, the model re-evaluated between rounds, so each sees its
      feeders' new outputs (this also removed an extra sample of delay after a
      ZOH). Unit Delay holds two states, like Memory. Blocks whose held output
      does not read their input (`Block.held_reads_input`: Unit Delay, Memory,
      Counter, forward Euler, strictly proper filters) act first, which
      resolves discrete loops; a loop without one runs with a warning. The
      conditional subsystems' holds act at events, not at sample hits, so
      they were not affected.
- [x] A fixed-step run does not log its final instant (`_fixed_step` records
      only the edges before `t1`). **S** *Done 2026-11-03.*

Speed (profiled 2026-11-27; the open items are in the roadmap):

- [x] **Check `pid_saturation`'s 51 solver restarts.** It made 10,400 RHS
      calls and restarted `solve_ivp` 51 times for a 7-state linear loop with
      one step input, so the fixed-step `ode4` beat RK45. **S** *Done
      2026-11-28: a bug, chattering in the limited Integrator.* Measured with
      `tools/sim_restarts.py`, which logs every restart with its time, the
      crossing value that fired and the modes it changed. One restart was
      real (the integral `I_a` reaching 1.5 at t = 0.386984); the other 50
      fell between t = 2.287248 and 2.287250, all on `I_a`'s upper-limit
      crossing, with a value of +0 and no mode changing. The Integrator
      decided "held at the limit" live from its state and its input's sign,
      with no latched mode and no crossing on the input. When the error
      changed sign the state left the limit quadratically (the input is zero
      there), so `x − upper` sat on zero and re-fired on rounding errors
      until the chatter guard stopped latching for the **rest of the run**:
      every crossing after 2.29 s, the clip's included, was stepped over
      unlatched, and the clip's output came out 9.5e-4 off. Simulink's
      Integrator latches a saturation mode and has a separate crossing for
      leaving it, and its Saturation detects one crossing per limit hit. The
      Integrator now does the same: a latched mode (+1 held upper, −1 held
      lower, 0 free), whose crossing value per limit is `x − limit` while
      free and the input while held (or while the state sits on the limit),
      the output is the limit while held, and a state past a limit is put
      back on it (a fixed step overshoots inside the step). After: 5
      restarts, each changing a mode: `I_a` reaching (0.386984), `I_a` and
      `u_a` releasing together as the error changes sign (2.289281), and
      the windup half's clip leaving, re-entering and leaving its limit
      (4.639251, 7.453565, 8.396784), its real overshoot cycle. 2,195 RHS
      calls instead of 10,424; 10 s of RK45 in 1.4 s instead of 5.3 s on the
      same machine (busier than the 2.95 s profile). RK45 at rtol 1e-6 and
      1e-9 now agree to 3e-10 (before: 1e-6 in the plant outputs, 9.5e-4 in
      the clip); `ode4` is as close to the RK45 answer as before or closer
      (the clip 5e-4 instead of 2.6e-3). Tests in
      `test_sim_zero_crossings.py`: a saturating PI loop with a limited
      integral restarts twice, as often as it really crosses, at the
      analytic instants; it does not depend on the tolerance; a fixed-step
      run keeps the state within the limits.

### Phase 3: Plotting (core done 2026-11-03)

Plotting stopped at 2-D lines and bars, and figures are a large share of what people use
MATLAB for. The plot functions moved to `console/lib_plot.py`, a mixin like the other
`lib_*` groups. 2-D axes are still drawn by pyqtgraph (`ui/console/figure_view.py`);
3-D axes and pies are drawn by a new matplotlib renderer, `console/figure_mpl.py`,
embedded in the figure, which also writes PDF/EPS and the live report's figures, so
every spec saves however it was made. Tests: `tests/golden/test_lib_plot.py`
(headless) and `test_plot_ui.py`; the self-test checks the 3-D, contour and PDF/EPS
paths the frozen build would otherwise only reach on first use.

- [x] `scatter`, `errorbar`, `area`, `fill`, `patch`, `pie`, `text`, `xline`, `yline`,
      `yyaxis`, `tiledlayout`/`nexttile`, `annotation`, `colororder`. **M**
      *Also `bar(..., 'stacked')`, a real `barh`, `subtitle`, `cla`, `lines`, and axes
      handles: `ax = nexttile`, `gca` or `subplot` passed first to `plot`, `title` and
      the rest. Line specs in any order (`'o-r'`), their colours and `'Color'`,
      `'LineWidth'`, `'Marker…'` and `'DisplayName'` are now honoured; before, the
      colour letter was ignored for the theme's cycle, which stays the default.
      `legend` honours the four corners of `'Location'`.*
- [x] 3-D: `plot3`, `surf`, `mesh`, `contour`, `contourf`, `quiver`, `meshgrid` (check
      it exists), `view`, `zlabel`, rotate with the mouse. **L**
      *Also `scatter3`, `quiver3`, `fill3`, `surfc`/`meshc`, `zlim`, `shading`,
      `peaks`, `axis` modes (`equal`, `tight`, `ij`, `off`, six limits) and
      `lims = axis`/`xlim`. No OpenGL in the bundle, so 3-D is matplotlib's mplot3d:
      drag to turn, right-drag to zoom; `[az, el] = view` does not read the
      mouse's angle back. Contours are traced by contourpy (matplotlib's) and drawn
      by pyqtgraph, so they overlay plots and read out on hover. `C = contour(...)`
      returns MATLAB's contour matrix. `meshgrid(x, y, z)` is done (Phase 4).*
- [x] Images: `imagesc`, `image`, `imshow`, `colormap`, `colorbar`, `caxis`. **M**
      *Also `clim` and the colour-map functions (`jet(n)`, `gray(n)`, …). `parula`
      is MathWorks' own, so it is viridis. True-colour (m×n×3, 0–1) images work now;
      `imread` is still to do (listed below); `imshow` of doubles is black at 0 and
      white at 1, as in MATLAB, and `imshow` of `uint8` spans 0–255 (Phase 4).*
- [x] A data cursor and a hover readout in `ui/console/figure_view.py`. **M**
      *Every 2-D curve, marker, bar, contour and reference line reads out on hover
      (the analysis tabs' `HoverReadout`); an image reads out its pixel. A click
      pins a data tip, a click on the tip removes it, and the plot menu has
      Remove data tips. 3-D axes show matplotlib's coordinate line; data tips on
      them came 2026-11-09 (below).*
- [x] Export figures to PDF and EPS alongside PNG/SVG, and `exportgraphics`. **S**
      *PDF and EPS are drawn by matplotlib on a white page, for papers; PNG, JPEG,
      TIFF and SVG are the figure as on screen, a picture at `'Resolution'` or
      `print -r300`. EPS drops transparency, as PostScript must.*
- [x] Let annotations typed at a later prompt reach the current figure (`title`,
      `legend` on a separate line), as MATLAB allows. Today they must be on the
      plot's line. **M** *The prompt keeps its figures (and `hold`) from line to
      line; reading the current axes marks its figure touched, and at the end of
      the line touched figures are redrawn in place in their tab. A figure closed
      in the window is forgotten, so nothing brings it back. A script run still
      starts with none.*
- [x] `figure(n)` going back to figure `n`, and `gcf` following the selected tab. **S–M**
      *Done 2026-11-09:* figures carry a number (`FigureSpec.number`); `figure(n)`
      selects it or opens it with that number, and the next plot replaces its
      contents. `gcf` follows the selected tab, `close(n)`/`close` and `clf`
      keep numbers and tabs consistent. Help pages for `gcf`, `close`, `clf`.
- [x] Data tips on 3-D axes, and the live colour map of a mesh after a theme switch
      without a redraw. **S each** *Done 2026-11-09:* `figure_mpl.DataTips3D`: a click
      (not a drag) pins a tip on the nearest vertex, a click on a tip takes it off;
      tips are artists in the axes, so they turn with the view.
      `figure_mpl.retheme` recolours a drawn canvas in place on a theme switch, so
      the camera, the tips and the colour map survive it.
- [x] `histogram` and `stem` pages, and the rest of the plotting commands that still have
      none (`stairs`, `semilogy`, `loglog`, `saveas`, `print`, `sgtitle`, `close`,
      `clf`, `gcf`). **S** *Done 2026-11-09:* eleven pages, listed under Plotting
      and Plot types.

### Phase 4: Running other people's MATLAB code (2026-11-09 to 2026-11-11)

This is what decides whether a colleague's `.m` file runs. *Started 2026-11-09 (0.16.0):*
the cheap items are done; the large types are not.

- [x] An error for an unknown name that says when the function is a MATLAB one Evans
      does not have yet, so the user knows they haven't mistyped it, with a link to
      a "not in Evans" list. **S** *`console/matlab_names.py` holds the list and the
      "Not in Evans" help page is built from it; a test fails if a listed name is
      later implemented, or the page goes stale.*
- [x] Everyday basics found missing while writing the help pages: `magic`,
      `fileread`. **S**
- [x] `eval`, `evalin`, `feval`, `str2func`, `func2str`, `exist`, `inputParser`,
      `validateattributes`, `nargin(fn)`. **M** *Done 2026-11-09, `console/lib_lang.py`,
      and `inputParser` (done 2026-11-09 in `matlab_runtime.InputParser`:
      `addRequired`/`addOptional`/`addParameter`/`addSwitch`/`parse`, `Results`,
      `Unmatched`, `UsingDefaults`, validators, name matching as MATLAB's). `eval` runs in the base workspace; inside a function it
      reads variables and refuses to set them. `evalin` takes `'base'` only. `nargin(fn)`
      is not reachable inside a function, where `nargin` is the call's own count.
      The operators exist as functions (`plus`, `minus`, …) so `@plus` works.*
- [x] **`c{:}` / `varargin{:}` in a call's argument list.** Found 2026-11-09 from a
      lab (`ore.m`, which forwards `varargin{:}` to a recursion function). The cell is
      not expanded into separate arguments: `f3(c{:})`, `fwd(1,2,3)` with
      `f3(varargin{:})`, `fh(1,2,varargin{:})` and `@(varargin) f3(varargin{:})` all
      fail with a raw Python `TypeError`, while `sprintf('%s,', c{:})` on a builtin
      works. Fix at the call site so a cs-list expands to zero or more arguments,
      mixed with fixed ones; also check `[c{:}]`, `{c{:}}` and
      `[varargout{1:nargout}] = f(...)`. `varargin` itself is already a list of the
      surplus arguments (`matlab.py` ~1357). The repros
      are tests in `tests/golden/test_lib_lang.py`. **M** *Done 2026-11-09: the
      translator splices `c{:}` into argument lists and matrix rows
      (`cell_list` in the runtime), and `@(a, varargin)` lambdas take any number
      of arguments. `[varargout{1:nargout}] = f(...)` works since 2026-11-11.*
- [x] **MATLAB-style errors for user functions.** Too many arguments should say
      `Too many input arguments.`, and a missing parameter that is used should say
      `Not enough input arguments.` or name the variable, not `NoneType` arithmetic.
      Anonymous functions and handles must say the same, not `<lambda>() takes 1
      positional argument`. Keep whatever supports `nargin` and `exist('x','var')`.
      **S–M** *Done 2026-11-09: a function takes `*_extra` and raises `Too many input
      arguments.`; a missing parameter is still `None` inside (so `nargin` and
      `exist` work) and a failure that touches it is reported as `Unrecognized
      function or variable 'b'.` (`friendly()` in the runtime, also what `catch e`
      sees, with MATLAB identifiers). Handles say `Too many/Not enough input
      arguments.`*
- [x] **Errors name the function and line,** in MATLAB's form (`Error using f (line 2)`
      then `Error in ore (line 10)` with the source line), instead of `Error in
      line 11`. This misled the lab user twice. Keep the Python traceback behind a
      debug flag. **M** *Done 2026-11-09: `Error using f (line 2)`, the message,
      then `Error in g (line 5)` and the source line for each caller, down to the
      script (`Error in line 10`). Function files are compiled per chunk under
      `<name.m:line>` and registered in `Runtime.frames`. `Interpreter.debug_errors`
      or `EVANS_DEBUG=1` appends the Python traceback. A failure outside any
      function keeps the short `Error in line N:` form.*
- [x] A script file named with dots (`C.3.2.m`) cannot be called by name in MATLAB;
      say what Evans does and give a clear message. **S** *Done 2026-11-09: typing
      `C.3.2` or `C.3.2.m` says the name is not valid and suggests `C_3_2.m` or Run
      from the editor. Evans has no `run('C.3.2.m')` yet.*
- [x] Nested functions that share the parent's variables. **M** *Done 2026-11-09:
      a function met before its parent's `end` is nested when it has an `end` of its
      own; it becomes a closure defined at the top of the parent, and the variables
      both use are `nonlocal`. Files where every function runs to the next
      `function` are unchanged.*
- [x] Integer and single types: `int8`…`uint64`, `single`, `logical()`, `double()`,
      with saturation. Images and hardware data depend on them. **M** *Done
      2026-11-09 (`console/numtypes.py`, `lib_types.py`). Values are numpy
      integer and float32 scalars and arrays; arithmetic runs in double and is
      cast back, rounding half away from zero and saturating, so `int64` and
      `uint64` beyond 2^53 are not exact. An integer meets a double (or single)
      and stays an integer; two integer classes are an error. Also `cast`,
      `intmax`/`intmin`/`flintmax`/`realmax`/`realmin`, `isinteger`/`isfloat`,
      `idivide`, `bitand`/`bitor`/`bitxor`/`bitshift`/`bitcmp`, `zeros(…,'int8')`
      and `'like'`, and `imshow` of `uint8` spans 0–255. Library functions
      keep an integer input's class only when MATLAB's do (`max`, `abs`,
      `sort`, `reshape` …; not `sum` and `prod`, which give a double, see the
      reference corpus); the rest hand back doubles. Display is
      the classic form (`x = 5`, no `int8` banner). Not done: `typecast`,
      integer-valued `containers.Map` keys (still stored as doubles), N-D.*
- [x] `containers.Map`. **S–M** *Done 2026-11-09. A handle; text or double keys
      (other key types are stored as doubles until integer types exist);
      `copy` and `Map` arrays are not done. The translator turns
      `containers.Map(...)` into a runtime call that yields to a user variable
      called `containers`.*
- [x] A real `table`: constructor, `T.col`, row filtering, `height`, `width`,
      `sortrows`, `join`; then `datetime`, `duration`, `timetable`. **L**
      *Done 2026-11-09.* `table` with `'VariableNames'`, `'RowNames'`,
      `'Size'`; `T{rows, cols}`; assignment (`T.col = …`, `T.x(i) = …`,
      `T(i, :) = {…}`, growing past the end, `T{…} = …`, `T.Properties.*`);
      `T(rows, :) = []`; `addvars`, `removevars`, `renamevars`, `movevars`;
      masks; `head`, `tail`, `summary`, `sortrows` (matrices, cell text and
      tables), `unique`, `[T1; T2]`, `[T1, T2]`, `join`, `innerjoin`,
      `outerjoin`, `groupsummary`, `varfun`, `rowfun`, `findgroups`,
      `splitapply`, `table2cell`, `cell2table`, `table2struct`. `datetime`
      (parts, text, formats, `ConvertFrom`), `duration` and the unit
      functions, `calmonths` and friends, `between`, `dateshift`, `weekday`,
      `timetable` indexed by number, mask, exact time or `timerange`, and
      `fitlm` with its coefficient table and summary (linear terms only) with
      `predict`. *Left out:* time zones, categorical, `stack`/`unstack`,
      `retime`/`synchronize`, matrix-valued variables, `fitlm` interactions,
      a datetime's two-line display, `plot` of a datetime axis.
- [x] String arrays as their own type (`numel("abc") == 1`, `["a" "b"]`), distinct
      from `char`. **M** *Done 2026-11-09. `"abc"` is a `Str` (a `str`
      subclass, so every text function takes it); `["a" "bc"]` is a `StrArray`
      (a cell subclass of `Str`). `+` joins, `==`/`<` compare, `string`,
      `strlength`, `isstring`; `upper`, `strrep`, `strsplit`, `join` … give
      strings back for strings. Not done: assigning into a string array keeps
      cell rules, `missing`, `<missing>` and `strings(n)`, string `.^`/`*`
      errors only name the operator.*
- [x] N-D arrays (`zeros(2,2,2)`, `cat(3,…)`, `permute`, `squeeze`). The 2-D
      assumption runs through the runtime, so this is a large change. **L**
      *Numeric and logical arrays and cells of any rank: `zeros`/`ones`/`rand`/
      `randn`/`cell`, `size`/`ndims`/`numel`, indexing and assignment with any
      number of subscripts (growing, deleting a page) and column-major linear
      indexing, `cat`, `permute`, `squeeze`, `reshape` (with `[]`), `repmat`,
      `meshgrid(x,y,z)`, `ndgrid`, reductions, `max`/`min`, `cumsum`, `sort`,
      `any`/`all` along a dimension, broadcasting, and display as `ans(:,:,k)`
      pages. `A'` and `A*B` refuse N-D arrays, as MATLAB does; most
      other functions see the `A(:,:)` view.*
- [x] `classdef` (properties, methods, constructors, handle classes). **L** *Done
      2026-11-09, `console/classes.py` and the parser in `matlab.py`. Value and
      handle classes, attributes (`Access`, `Constant`, `Dependent`, `Static`),
      `get.`/`set.` methods, inheritance with `obj@Super(...)` and
      `method@Super(obj)`, operator overloading, `disp`/`display`, events and
      enumerations. Not done: arrays of objects, `subsref`/`subsasgn`,
      property validation, `dynamicprops`, `@Class` and `+pkg` folders.*
- [x] `sparse`, `speye`, `nnz` and the iterative solvers, on `scipy.sparse`. **M**
      *Done 2026-11-09:* `sparse` (all five forms), `speye`, `spalloc`, `spones`,
      `sprand`, `full`, `issparse`, `nnz`, `nonzeros`, `nzmax`, `spfun`, `spdiags`
      (build, extract, replace); `pcg`, `gmres`, `bicgstab`, `bicg`, `minres`
      (flag, relres, iter, resvec, `M1`/`M2`, `x0`); `eigs` (symmetric and
      general, `'smallestabs'` and a shift) and `svds`. A sparse matrix is a
      `Sparse` value (`lib_sparse.py`): `+ - .* * \ / ^ '`, comparisons,
      indexing, `A(i,j) = v`, `A(:,k) = []` and `[A B; C D]` keep it sparse where
      MATLAB does; `size`, `abs`, `sum`, `find`, `diag`, `norm`, `kron` work on
      the sparse form and any other function is handed `full(A)`. A single
      element `A(i,j)` is a plain number, and writing elements one by one is
      slow (build with `sparse(i,j,v)`). Not done: function handles as `A` in
      the solvers or `eigs`, `lsqr`, `ilu`, `ichol`; they stay on the not-in-Evans
      list.
- [x] `.mat` v7.3 (HDF5) through h5py, a new dependency. **M**
      *Done 2026-11-09, h5py added* (`matfile73.py`): `save ... -v7.3` (and
      `-append` onto a 7.3 file) and `load` of both numbers, text, logicals,
      complex, empty, cells (through `#refs#`), structs, struct arrays and sparse
      matrices. Tables, function handles and classes in a MATLAB-written file are
      skipped with a warning. The writer follows MATLAB's layout from its
      documentation; it has not been opened in MATLAB itself.
- [x] Save live scripts back to `.mlx`, not only to plain live `.m`. **M**
      *Found already done:* the editor's Save keeps an `.mlx` an `.mlx`, Save as
      offers both, and it warns before dropping captions and templates (`.mlx`
      has no place for them). Added a test that the three SiPro labs, saved by
      MATLAB R2023a, read back the same after Evans writes them again. The writer
      has still not been opened in MATLAB.
- [x] `uigetfile`, `uiputfile`, `inputdlg`, `msgbox`, `questdlg`, `waitbar`, `ginput`,
      and `input` at the console prompt. **M**
      *Done 2026-11-09:* also `uigetdir`, `listdlg`, `errordlg`, `warndlg`,
      `helpdlg` and `keyboard`. The commands ask a *dialog host*
      (`console/dialogs.py`), like the figure and app sinks: the window installs
      Qt dialogs, and anything else (a test, a headless run) gets a scripted host
      that records the question and answers Cancel. `input` and `keyboard` read a
      line from the console's own prompt; `ginput` waits for clicks on the figure
      on top. `waitbar(h)` is closed by `close(h)` or `delete(h)`. `input`
      evaluates in the base workspace; `msgbox` waits until closed, unlike
      MATLAB's.
- [x] **Crashes and raw Python errors found while writing help pages** (2026-11-24),
      fixed 2026-11-28, tests in `tests/golden/test_crash_messages.py`; the pages
      are revised. A library function called with too few or too many arguments
      says "Not enough input arguments." or "Too many input arguments." (`friendly`
      in `matlab_runtime.py` recognises the refused call: the deepest frame is the
      one forwarding the arguments), which covers `fft()`, `freqz()`,
      `findpeaks()`, `butter(2)`, `ode45(f,[0 1])`, `fzero(f)`, `fminsearch(f)`,
      `gt(1)`, `log10(1,2)`, `ceil(1,2)`, `cd('a','b')` and `pwd(1)`.
      `[A,B,C,D] = butter(...)` (and `cheby1`, `cheby2`, `ellip`) go through
      `zpk2ss`; the matrices are one realisation, not MATLAB's own. `save` of a
      function handle or table names the class it cannot write; a string is saved
      as char. `fft` of text or a cell and a `filter` `zi` of the wrong length give
      MATLAB's messages. `cd ..` and `cd .` work as commands. `all`/`any` take
      `'all'` and reject a dimension that is not a positive whole number. The
      elementwise maths (`_ew`) read char as codes where MATLAB does (`abs`,
      `floor`, `ceil`, `fix`, `real`, `mod`, ...), refuse char elsewhere and
      string, cell, struct and handle everywhere with "Undefined function ...
      for input arguments of type ..."; `floor`/`ceil`/`fix` of complex round
      each part; the floating-point functions keep `single` (`SINGLE_KEEP` in
      `numtypes.py`). Relational operators refuse cells and structs, compare
      complex numbers by real part, compare a number with char codes, and say
      "Arrays have incompatible sizes for this operation.". `addpath` warns
      about a missing folder and refuses a cell or a number. In a script,
      `x = 1; clear x; x` is "Unrecognized function or variable 'x'." and
      `pi = 3; clear pi; pi` is 3.1416: a name cleared after it is assigned is
      read through the runtime (`_cleared_names` in `matlab.py`). Left open:
      `genpath`, `path`, `pathsep`, `tempdir`, `tempname` (new functions), and
      `clear` inside a function, which does nothing (Phase 0).

### Phase 6: Platform and trust (the finished items)

Professional users need this before Evans can be used for paid work.

- [x] **Autosave and crash recovery.** Nothing is saved on its own today. Write a
      recovery copy of every unsaved document (editor scripts, live scripts, Model
      tab diagrams, console history, the workspace) to a folder under the user's
      app data every minute or so and after each edit pause, never over the real
      file. On the next start after a crash, offer to restore them. Add a setting
      for the interval and for turning it off, delete the copy on a normal save or
      close, and keep the last few versions of a model. Test with a simulated kill
      mid-edit. **M** *Done 2026-11-10, `ui/recovery.py`:* each running Evans
      has a folder under app data (`recovery/session-<pid>-<start>`) with a
      heartbeat; on a timer it writes the unsaved script tabs, the live script
      and the diagram (when they differ from their files), each through a
      temporary file and a rename, and keeps three earlier copies of the model.
      A clean quit deletes the folder. At the next start a folder whose Evans is
      gone (or whose heartbeat stopped) is offered back: Restore / Discard / Ask
      next time; restored documents come back unsaved and nothing touches the
      real files until the user saves. File ▸ Autosave for crash recovery turns
      it off and sets 30 s – 5 min (1 min by default). Tested with a real
      process killed mid-session (`tests/golden/test_recovery.py`). *Left out:*
      the workspace (a `save` of it can be large and not every value can be
      written), copies on an edit pause (only the timer), and restoring the
      earlier model copies from the dialog (they stay in the folder only until
      the user answers). The console history was already saved after every
      command.
- [x] **Ask before quitting with an unsaved model or live script.** Found while
      doing autosave: only the script editor's tabs are settled on quit
      (`confirm_close_all`). The Model tab and the Live editor have no unsaved
      mark and no prompt, so a quit drops their changes silently, and the Model
      tab's Save always asks for a file (it does not remember the one it came
      from). The baselines autosave now keeps (`SimTab.mark_saved`,
      `LiveScriptEditor.mark_saved`) are the "is it unsaved?" test this needs.
      **S–M**
      Done: the Live tab's file name and a new file label at the Model tab's
      bottom right carry the `●` mark, kept current from the cells' edits
      and the canvas's `model_changed` (no polling). Quit settles script
      tabs, then the live script, then the model (Save / Discard / Cancel,
      shared helper `ui/unsaved.py`); a Save whose file dialog is cancelled
      counts as Cancel. Open, Open Recent, File ▸ Examples and double-clicking
      a workspace model ask before replacing unsaved content. Running cells
      or a simulation never counts as a change: the comparison is the live
      .m text (no outputs) and the model's JSON (a run uses a compiled
      copy). Left as it was: a console Simulink command that puts another
      model on the canvas does not ask (a script should not stop on a
      dialog), and a model shown from the workspace counts as unsaved.
- [x] **Rename the model file extension `.fmdl`** (FauxMatlab model, a leftover of the
      old name). The new extension is `.evx`, chosen
      2026-11-09 after a search found no common program using it (`.evm` was the
      runner-up). Save new files with it,
      keep reading `.fmdl` for good, offer "Save as new format" on an old file and
      never rename on open, register the new type in the Windows installer and the
      macOS bundle (file association and icon), update File > Open/Save filters,
      the examples under `src/evans/examples/`, `tools/build_examples.py`, the help
      pages, the site and the tests. The `"format"` tag inside the file stays
      readable as it is (CLAUDE.md lists it as a naming exception) and gets a
      version field instead. **S–M**
      *The flow, decided 2026-11-09:* opening a `.fmdl` works as now. The first
      plain **Save** on it shows a one-time prompt ("Evans is moving to a new
      model file, `.evx`. Save this one in the new format?") with *Save as .evx*
      and *Keep .fmdl this time*, and Save then writes `name.evx` beside the
      original. Rules: the original is never deleted or renamed, and the new file
      is written completely before anything else happens; Open, `open_system`,
      `sim`, referenced models and script links try `.evx` first, then `.fmdl`;
      Save As offers both types, so a copy for someone on an older Evans can still
      be saved as `.fmdl`; autosave never converts and never asks; a file already
      in `.evx` never sees the prompt. The patch notes tell users that older
      versions cannot open `.evx`.
      *Done 2026-11-11:* as decided. `sim/model.py` holds the suffixes and the
      `.evx`-first lookup, and writes a model to a `.part` file that is then
      swapped in, so a failed save leaves the old file whole. The Model tab
      now remembers its file (`SimTab.model_path`): **Save** writes to it and
      **Save As…** asks, offering `.evx` and `.fmdl`. An example, the starter
      model and one the console puts on the canvas have no file, so Save asks
      where. If `name.evx` already exists, Save as .evx opens Save As instead of
      overwriting it. A recent `.fmdl` with a newer `.evx` beside it opens the
      `.evx`. The installer task is now `modelassoc`, covering both types.
      Left for later: the release's patch notes must say older versions
      cannot open `.evx`. Referenced models and script links do not exist yet;
      when they are built, use `find_model_file`.
- [x] **Full test run crashes in garbage collection (Windows).** Found while
      doing the `.evx` rename (2026-11-11). With that branch, `python -m
      pytest` died with "Windows fatal exception: access violation" during
      garbage collection three times. It was in `test_symbolic.py` twice
      (`test_numden_and_sym2poly_make_a_tf`, and in `inv`), and once in
      `test_plot_ui.py::test_a_theme_switch_recolours_a_mesh_without_redrawing`
      (pyqtgraph `AxisItem.paint`). It follows test-run allocation, not any
      one test: it needs both updated tests that now run through,
      `test_sim_editing.py::test_the_examples_show_what_they_promise` and
      `test_sim_workspace.py::test_save_and_load_by_name`, and neither alone
      triggers it. Neither makes Qt objects. HEAD without the branch runs the
      same files clean, and main has crashed like this at least once
      before. A `gc.collect()` after every test removes it (run time ×2.5);
      once per file does not. The real app survives opening, running and
      saving every example and both prompt answers. Likely a PySide6/pyqtgraph
      wrapper left by an earlier Qt test and collected late: find which
      test, and delete its widgets properly. **S–M**
      *Fixed, 2026-11-11:* not a leftover widget. matplotlib's Qt canvas
      queues its redraw (`draw_idle`: a data tip, a theme switch, a rotation)
      on a zero-length timer. `test_plot_ui.py`'s 3-D tests closed and
      dropped a view before that timer fired, so the redraw ran on a canvas
      whose Qt side was gone. `height()` raised inside the timer callback,
      and PySide6 6.10 then released an object it did not own, the canvas
      class's own `paintEvent` function. Whatever touched that freed memory
      next crashed: a paint, or the next garbage collection, wherever the
      run happened to be. Found with a probe that collected after every
      module, then a walk over `gc.get_referents` that stopped on the
      dangling pointer. The figure view now builds its canvases from a
      subclass whose queued redraw does nothing once the canvas is deleted
      (`figure_view._canvas_class`). App code, not a test: closing or
      rebuilding a 3-D figure with a redraw still queued could hit it too.
      Test: `test_a_redraw_queued_for_a_deleted_canvas_does_nothing`.
- [x] Install page: step-by-step for an unsigned Windows installer (SmartScreen
      > More info > Run anyway) and an unnotarised Mac app (Privacy & Security >
      Open Anyway). **S** *Already there (checked 2026-11-11):*
      `site/pages/install.html` has `#smartscreen`, `#gatekeeper` and `#unsigned`.
- [x] **Mac update path** (the part of "Auto-update on macOS" that 1.0 needed). *Done
      2026-11-11: the update check reads the `.dmg` asset on a Mac and the installer
      `.exe` elsewhere (`update.asset_pattern`), and the Mac prompt opens the `.dmg`
      download.* Before that, the Mac app checked GitHub at launch
      (`update.is_packaged`) and offered the release page because it cannot replace
      itself, but it read the Windows `.exe` asset's presence and checksum, so a
      release whose Windows build was missing would have hidden the update from Macs
      too. Self-update stays open in the roadmap: with the ad hoc signature CI uses,
      Gatekeeper quarantines a downloaded replacement, so it needs notarisation first.
- [x] **The MATLAB reference corpus, recorded.** MATLAB R2023a Update 2's answers to the
      496 probes in `tools/matlab_reference/evans_reference.m`, recorded 2026-11-13 on
      the school computer with the Control, Signal and Optimization toolboxes, are in
      `tools/matlab_reference/evans_reference.mat`. A one-off replay through
      `Interpreter.run_script` (2026-11-14) gave 424 of 492 usable probes in agreement
      and 68 not. Left out: probes 472, 476 and 477 (that computer has MOSEK on its
      path, and its `linprog`/`quadprog`/`intlinprog` answered instead of MATLAB's)
      and 488 (a datetime display format, not a real difference). The checker and the
      remaining differences are open in the roadmap.
      - [x] **Silent wrong answers (32).** The worst kind; fix these before 1.0. **M**
            *Fixed 2026-11-18, all 32; each has a case in
            `tests/golden/test_confident_liars.py` (class, size and value as
            recorded) and `test_types.py`.*
            - Char matrices: `['ab'; 'cd']` and `lower(['A';'B'])` give a cell,
              not a 2×2 / 2×1 char (176, 228). (fixed 2026-11-18: a
              `CharMatrix` value for char arrays of more than one row; it
              indexes, converts with `double`, shows as `2×2 char array`, and
              rows of different lengths are an error. Not yet: `char(a, b)`,
              `strvcat`, and char matrices inside other functions.)
            - `x = 5; x(2) = 7` makes the array `int64` (319). (fixed
              2026-11-18)
            - `double("3.5")` gives the character codes, not 3.5 (252). (fixed
              2026-11-18)
            - `sum`/`prod` of integers saturate in the integer class; R2023a
              gave the true value as a `double` (51, 52, 405). (fixed
              2026-11-18. Settled from the recording, not from `which sum`:
              `evans_reference.mat` holds class `double` and the unsaturated
              values 200 and 40000 for probes 51, 52 and 405, so the Phase 4
              note that `sum` keeps the integer class was wrong for `sum` and
              `prod`; `cumsum`, `max`, `abs` … still keep it, and `single`
              stays `single`. The `which sum` re-record below is still worth
              doing, to rule out a shadowing `sum` on that machine.)
            - Edge cases: `1/-0` is `+Inf` (34); `rem(5,0)` is not NaN (6);
              `size(1:0)` is `[0 0]`, not `[1 0]` (69); `sum`/`mean` of
              `zeros(0,3)` give one value, not 1×3 (110, 114); `sum(x, [1 2])`
              adds over the wrong dimensions (151); `eps(single(1))` is a
              `double` (30); after `for k = 1:0`, `k` should exist as `[]` (318);
              `s(5) = 'e'` on a 3-char string should pad with char 0 (158).
              (all fixed 2026-11-18; `eps` is now a function, `eps(x)` works)
            - Text: `num2str` of a matrix gives one row (185); `int2str(2.5)`
              rounds to 2, not 3 (189); `mat2str` of logicals should say
              `true`/`false` (188); `sprintf('%s', 65)` gives `'65'`, not `'A'`
              (206); `strcmp(cell, char)` returns one value (226); `regexp`
              tokens are nested one level too deep (221); `strcat({'a '}, 'b')`
              gives a char (175); `string(1/3)` should be `"0.33333"` (251);
              `sprintf` with a string format should return a string (264, 265).
              (all fixed 2026-11-18; 221 already matched by the time it was
              checked, so it only gained a regression test. `num2str` of a
              row with fractions, `[1.5 2.25]`, now spaces like MATLAB too.)
            - Control: `pole` returns a complex row, not a real column (412,
              440, and `rlocus` columns in 446); `freqresp` squeezes to a column
              (435); `margin` when the gain is exactly 1 at DC (418: MATLAB gives
              Pm −180, Wcp 0; Evans Inf, NaN). (all fixed 2026-11-18: `pole`
              is a real column when no pole is complex, `freqresp` is
              `ny×nu×N`, a piece of a complex array with no imaginary part is
              real so `r(:, 1)` of `rlocus` is real, and `margin` reports
              Pm −180 at Wcp 0 for a unit DC gain.)
            - `interp1(..., 'nearest')` breaks a tie downwards (367). (fixed
              2026-11-18)
- [x] A startup-time test and budget, and a size budget. The `dist/Evans` folder is
      343 MB. **S** *Done 2026-11-11:* `tests/test_startup_budget.py` (cold window
      build, median 9.3 s here, budget 20 s, `EVANS_STARTUP_BUDGET_S` to override);
      CI runs `tools/check_size.py` on `dist/Evans` (395 MB), the installer (140 MB)
      and the `.dmg` (126 MB): 0.24.0 plus 15%.
- [x] A `CHANGELOG.md` in the repo and a stated stability policy. **S**
      - [x] `CHANGELOG.md`, *done 2026-11-11:* every version from 0.9.0 to 0.20.0,
        a "before 0.9" entry and an Unreleased section. `tests/test_changelog.py`
        fails when the current `evans.__version__` has no section.
      The stability policy was decided 2026-11-11 (part 5) and stated in the README's
      and the site's "Stability" sections; its text is in the roadmap's 1.0 section.
- [x] Fix the `pyproject.toml` comment that still says "432 tests". **S**
- [x] **The MATLAB comparison's error cases and the kit dry run, 2026-11-28.**
      Tier 1: `single(1) + int8(1)` gave 2 and is now MATLAB's "Integers can only be
      combined with integers of the same class" error (`numtypes.check_pair`;
      comparisons still accept a single with an integer); `[c{:}]` over a cell of
      structs is a struct array (see Phase 0, found on the way). Tier 2, Python
      errors replaced by MATLAB's answer: `'abc' + 1`, `fliplr('abc')`,
      `str2num('[1 2 3]')` (evaluated as MATLAB, `[]` and `false` when it is not a
      matrix), `str2double('abc')` (`NaN`), `str2double` of a cell (an array of its
      size), `mean(A, 'all')` (all of `_reduce`'s users), `norm(tf, 2)` and
      `norm(tf, Inf)` (H2 and H-infinity norms, `Inf` when unstable),
      `zeros(3,0) * zeros(0,2)`, `char(a, b)`, `toc(t0)` (`t0 = tic` returns a
      `uint64` timer value), `d.bytes / 1e6` on an empty `dir` result (an operand
      that is a comma-separated list gives "Not enough/Too many input arguments."),
      and `save` inside a function (it saves the function's variables, found with
      `_caller_scope`). Tests at the end of `tests/golden/test_crash_messages.py`.
- [x] **The edge probe, steps 1 and 2, 2026-11-28** (the open roadmap item "Fix what
      the edge probe finds" keeps step 3). *Step 1:* `friendly()` turns a conversion
      error raised inside a library function (`float()`/`int()`/`complex()` of a
      struct, cell, text or complex value, NaN or Inf to an integer, `chr()` out of
      range, "only length-1 arrays") into "`name`: Invalid data type. Argument must
      be numeric, char, or logical." and its kin, with the identifier
      `Evans:invalidInputType` or `Evans:invalidInputValue`. It finds the function
      from the innermost library frame of `Runtime.call` on the traceback, and
      leaves the error alone when the user's own translated code ran after that
      frame (a function handle given to `arrayfun`). `tools/probe_edges.py` lists
      these calls in their own "generic" section instead of counting them as raw.
      *Step 2:* `dim_arg()` (a positive whole number; `'all'` and a vector of
      dimensions where MATLAB allows them) behind `sum`, `prod`, `mean`, `median`,
      `std`, `any`, `all`, `max`/`min` (which gained `'all'`), `cumsum`, `cumprod`,
      `flip`, `sort`, `size`, `cat`, `fft`, `fftshift`, `trapz` and `lib_stats`'
      `_axis_of`; `sort(A, 'all')` sorted nothing and now names the bad direction.
      `_size_values()` behind `_sizes` (`zeros`, `ones`, `nan`, `inf`, `true`,
      `false`, `rand`, `randn`, `eye`, `cell`, `repmat`, `randi`): `zeros([])` is
      0×0, `zeros([1;2;3])` is 1×2×3, a negative size is 0, and MATLAB's "Size inputs
      must be numeric/integers/scalar." (a non-whole size such as 1.5 used to be
      truncated). Probe, same 719 functions and 18,648 calls: **before**, 320
      functions leaking, 1,931 raw errors (1,148 distinct); **after**, 153 functions
      leaking, 880 raw (330 distinct), and 948 generic (748 distinct, in 230
      functions). Tests: `tests/golden/test_edge_probe.py`.
- [x] **The edge probe, step 3, 2026-11-28** (the roadmap item keeps step 4, the
      generic list). The shared causes were fixed once. *Data arguments:* a table
      in `Runtime.call` (`_DATA_ARGS`, `_DATA_NO_TEXT`) reads a char argument of
      `sum`, `mean`, `max`, `cumsum`, `diff`, `trapz`, `kron`, `polyval`… as its
      character codes (`sum('abc')` is 294), and gives MATLAB's "Undefined
      function 'f' for input arguments of type 'cell'." for a string, cell,
      struct or handle; the linear algebra and signal functions refuse char too.
      *`friendly()`:* an `AttributeError` on one of the call's own arguments is
      that "Undefined function" error (`pole(3)`, `damp('abc')`); numpy's
      broadcast error is "Arrays have incompatible sizes for this operation.";
      non-square input "Matrix must be square."; NaN in an SVD or `eig` is
      MATLAB's "Input to SVD/EIG must not contain NaN or Inf."; `contour` of
      less than 2×2 is "Z must be at least a 2x2 matrix.". *Values MATLAB gives
      that crashed:* `flip`, `sort`, `fftshift` of a scalar; `diff(5)` is `[]`;
      `fft([])` and `fft(x, 0)`; `norm(3)`, `norm([])`, a column's p-norm;
      `rank([])`, `poly([])`; `inv` of a singular matrix (warns, `Inf`);
      `det(2+1i)`; `sign(true)`; `deg2rad` of complex; `jet(-1)` and the other
      colour maps (0×3), `peaks(-1)`, `NaT(-1)`; `mat2str(A, n)` and of text;
      `sort('cab')`; `stepinfo` of a scalar or a matrix (one struct per column);
      `lu`, `qr`, `sqrtm`, `logm` of NaN; `fzero('sin', 3)` and `spfun` by name;
      `tf(K)` and `ss(D)` as static gains. *Wrong answers found* (in
      `tests/golden/test_confident_liars.py`): `ss(3)` was the number 3;
      `norm(x, 'abc')` was the 2-norm; `struct('a')` built an empty struct;
      `v({1})`, `'abc' + {1}` and `~{1}` read the cell as its contents. Also
      fixed in the runtime: `-{1}`, `1:{2}`, `v(struct(...))`. The rest are
      MATLAB's or Evans's own messages for wrong arguments (too many inputs to
      `kron`, `interp1`, `butter`; no inputs to `title`, `nyquist`, `tf`; a
      non-text file name; `pade`, `fitlm`, `sortrows`, `reshape`, `struct`).
      Probe, same 719 functions and 18,648 calls: **before**, 153 functions
      leaking, 880 raw errors (330 distinct), 948 generic (748 distinct, in 230
      functions); **after**, **no raw errors**, 848 generic (673 distinct, in 208
      functions). Tests: section 3 of `tests/golden/test_edge_probe.py`, which
      also probes thirteen of the fixed functions again.
- [x] **The MATLAB reference corpus checker and its tolerances, 2026-11-28.**
      `tests/golden/test_matlab_reference.py` loads `evans_reference.mat` (at
      `tools/matlab_reference/`, or where `EVANS_REFERENCE_MAT` points; it skips
      without it, as in CI) and replays all 496 probes, each in a fresh
      `Interpreter`, in about 10 s. It compares the class and size of `out` and its
      value after the recorder's own conversion (`plain` in `evans_reference.m`:
      strings as cellstr, datetimes as text, tables as a struct; an object by class
      alone), casting the saved integer types back by the recorded class. A probe
      that errored in MATLAB must error in Evans. Values agree to 1e-6 relative;
      `ode45` (378), `margin` (418, 419) and `stepinfo` (422) to 2 %, because
      MATLAB's own answers there are approximate (gain margin 8.0011 for the exact
      8; `stepinfo`'s peak time is 1.1 % off). `KNOWN` holds the 28 probes that
      still differ, each with its reason, and may only shrink: a listed probe that
      matches fails the test until it is removed. First run: 468 of 496 agree. The
      28: 23 where MATLAB answers and Evans errors, the re-recording's 472, 476
      and 477, and two new silent wrong answers, `bode`'s 1×N magnitude (420,
      421; open in Phase 0). `single(1) + int8(1)` (62) and `filtfilt`/`decimate`
      on short inputs (460, 470) agree: both sides error. Found on the way:
      `string` of a datetime is a char and ignores its format (open in Phase 0).
      A Qt-free test checks the comparison itself without the recording.
      *The roadmap item it closed:* a test under `tests/golden/` that skips when
      `evans_reference.mat` is not on the machine (the file is not in git), and
      otherwise replays every
      probe in a fresh `Interpreter`, compares class, size and value
      (cells, structs and strings included; MATLAB saves whole-number
      doubles as small integer types, so cast by the recorded `cls`), and
      keeps a list of known differences by probe id that may only shrink.
      A probe that starts matching fails the test until it leaves the
      list. **M**
- [x] **MATLAB answers, Evans raised an error: 21 of the 23 probes, 2026-11-28.**
      Missing functions, each with a help page and off the "Not in Evans" list:
      `xor`, `rot90`, `typecast`, `complex` (`complex(a, 0)` stays complex for
      `isreal` until arithmetic, as in MATLAB), `ismatrix`, `strtok`, `union`,
      `intersect`, `setdiff` (sorted or `'stable'`, numbers, text or cellstr,
      with their index outputs; not `'rows'`), `normest` (MATLAB's power
      iteration) and `covar` (the Lyapunov equation; `Inf` when unstable or a
      continuous `D`). Missing outputs: `[r, c, v] = find(...)` and
      `[C, ia, ic] = unique(...)`; `unique` was rewritten on the way and also fixes
      three silent wrong answers: a column or matrix input gave a row, every
      NaN but one was dropped, and text or a cellstr raised a Python error.
      It takes `'stable'`, `'first'`, `'last'` and `'rows'`. Calling forms:
      `[num, den] = ss2tf(A, B, C, D, iu)`, `[A, B, C, D] = tf2ss(num, den)`,
      `lqr(A, B, Q, R)`, `weekday` of a date number or text, `zeros`/`ones`
      with `'logical'`, `allmargin`'s MATLAB fields (`GainMargin` as a factor,
      `PhaseMargin`, `DMFrequency`, `Stable`, beside Evans's own; 451 compared
      to 2 % like `margin`), a new field set through one element of a struct
      array (`s(2).x = 1`) reaching every element, and the `'omitnan'` /
      `'includenan'` flags of `sum`, `mean`, `median` and `std`. `rot90` and the
      set functions keep an integer class. Tests in `tests/golden/test_lib_*.py`
      and `test_console.py`. Left open in Phase 6: `categorical` (496) and the
      time delays (445, 453). **M**
- [x] **The edge probe's runtime leftovers, 2026-11-29** (Phase 6; tests at the end of
      `tests/golden/test_confident_liars.py`). `if`, `while`, `&&` and `||` of a
      struct ran silently; now "Conversion to logical from struct is not
      possible." `diff(x, n, dim)` takes `dim`. `cell(2, 0)` and `cell(0, 3)` keep
      their size (and print "2×0 empty cell array"). `ss(A, B, C, 0)` expands a
      scalar `D` to `ny × nu`. **Comparing two integer classes:** `int16(2) >
      int8(1)` named the operator `+`; the relational operators now take two
      integer classes and compare exactly (`int64` against `uint64` past 2^53);
      arithmetic between them is still an error. `-struct(...)`, `1:{2}` and
      `v(struct(...))` (step 3) and the unsavable types in `save` (a clear
      "Cannot save variable" error) were already fixed. **S**
- [x] **The rest of the empty-cell sizes, 2026-11-29** (Phase 6; tests at the end of
      `tests/golden/test_confident_liars.py`). `repmat`, `cat`, `sort`, `circshift`,
      `flip`/`fliplr`/`flipud`, `cellfun`/`arrayfun` with `'UniformOutput', false`
      and the indexing of an N-D empty (`n3(:, :, 1)` is 2×0, `n3(:)` 0×1) keep the
      size of an empty cell (`Cell.empty_dims`; an N-D empty reports
      `(n1, n2·n3…)` to 2-D code). `[cell(2, 0), {1}]`, `[{1}, cell(2, 0)]`,
      `[cell(0, 3); {1, 2}]` and `cat(2, cell(2, 0), {1})` stop with "Dimensions of
      arrays being concatenated are not consistent." where they answered 1×1; a
      0×0 cell and `[]` still join as nothing. **Found on the way, worse than the
      empties:** `repmat({1, 2}, 2, 2)` answered a numeric 2×4 matrix,
      `sort({'b', 'a'})` a char array and `circshift({1, 2, 3}, 1)` a double array,
      so a cell lost its type; `repmat(struct(...), 1, 3)` an object array. Now
      they are cell, string and struct arrays (`_remap_cells`: the numeric
      function is given each element's position, then the elements are picked by
      the positions it returns); `[B, I] = sort(C)` and `'descend'` work on a
      cellstr, a cell with a non-text element stops with "Input argument must be a
      cell array of character vectors.". Pages `repmat`, `sort`, `circshift`,
      `cat`, `cellfun` and `arrayfun` are revised. **S**
- [x] **The empty-cell size and `save`'s unsavable variables, 2026-11-29** (Phase 6;
      tests at the end of `tests/golden/test_confident_liars.py` and in
      `test_matlab_library.py`). `cell(2, 0)` keeps its 2×0 through transpose
      (`0×2`), `[c, c]` (`2×0`), `[c; c]` (`4×0`), `reshape` and indexing such as
      `c(:, [])` and `c(:)`, in `size`, `isempty`, `numel` and the display
      (`Cell.empty_dims`; `_empty_cat_dims` for concatenation). `save` with no
      variable list, a wildcard or several names writes every variable it can and
      prints one warning per skipped one ("Variable 'f' of class 'function_handle'
      was not saved…"); a single variable named on its own still stops with "Cannot
      save variable". A function defined in a script is not counted as a variable.
      Page `save` is revised. **S**
- [x] **UI tests shared one registry key across processes** (found and fixed 2026-11-29;
      Phase 6, Tools; test at the end of `tests/golden/test_rename.py`).
      `QSettings(org, app)` always uses the native format (the Windows registry) and
      ignores `QSettings.setDefaultFormat`, so the INI redirect in `conftest.py` did
      not cover the layout and history stores: two pytest runs at once cleared each
      other's saved layout. Every store is now built by `persist.open_settings`, which
      honours a default format when one is set (the app never sets one, so it is
      unchanged); the suite sets INI in a per-run folder. **S**
- [x] **The recent-files list lost entries (investigated 2026-11-29; Phase 6, Tools;
      test at the end of `tests/golden/test_model_file_ext.py`).** The real list
      (`Evans History`, `recentFiles`) went from `C3_full.m, C.3.3.m, C36.evx, C35.evx,
      C34.evx, decodeur.m, codeur.m, C34.fmdl` to `C36.evx, C35.evx, C34.fmdl`, every
      file still on disk. No code path drops entries other than `remove()`, `clear()` and
      the limit: seeded in an INI store with that list, building the window, the Open
      recent menu, the Start page and `open_recent` of a model and of a script left all
      eight. `add` keeps `.m` and `.py`, there is no stem de-duplication, and `paths()`
      forgets only files `is_file()` calls missing. The tests cannot have written it:
      they use `EvansTest/PersistTest` (and, since the INI change, an INI file), and no
      test or tool names those files. The last write to the key was 09:09 local, while a
      Start page capture script ran from a worktree that already had `open_settings`
      (so on INI); the writer is not proven, most likely an ad-hoc script or a run of the
      app. One real hazard was found and closed: `paths()` wrote back the list without
      the files it could not see, so a folder that was briefly unreachable (a drive not
      mounted, a synced folder still connecting) emptied the list for good. It now
      forgets a file only when its folder is there and the file is not. **S**
- [x] **`bode`, `nyquist` and `nichols` with outputs crashed on a MIMO model** (found
      2026-11-29): fixed 2026-11-29. `[m, p, w] = bode(G, w)` is `ny×nu×N`, one
      response per input/output pair on one frequency grid (with no `w`, the widest
      of the pairs' own grids), the same for `nyquist`'s `re`/`im` and `nichols`.
      Plotting a MIMO model now says "plotting a MIMO model is not supported in
      Evans" instead of a Python error (the plot itself is open in Phase 4). Pages
      `bode`, `nyquist` and `nichols` are revised. **S**
- [x] **Small console gaps closed, 2026-11-29** (Phase 4 and the Phase 6 dry-run
      list; tests at the end of `tests/golden/test_lang_errors.py`,
      `test_lib_files.py` and `test_lib_system.py`). `nargin('f')`, `nargin(@f)`
      and `nargout('f')` / `nargout(@f)` work inside a function, where plain
      `nargin`/`nargout` is still the call's count (the translator emits
      `lookup(..., call=True)` for a called `nargin`/`nargout`, and a translated
      function now remembers its outputs: `Runtime.function_with`); a function
      without `varargin` no longer reports a negative `nargin` (its catch-all
      `*_extra` parameter was counted as `varargin`); `varargout` gives a negative
      `nargout`, an anonymous function 1. `run('file.m')`, `run file`,
      `run('C.3.2.m')` and `run('sub/x.m')` (changes into the script's folder and
      back, also after an error). New: `genpath` (skips `@`, `+`, `.` folders and
      `private`), `path` (read, set, two-argument form), `pathsep`, `filesep`,
      `tempdir`, `tempname`, `mfilename` (with `'fullpath'` and `'fullpathext'`;
      the editor's script file reaches the runtime as `Interpreter.script_file`),
      `matlabroot` (Evans' install folder), `version` and `ver` (Evans' own
      version), `lastwarn` (`warning` also takes an identifier now),
      `getReport` (basic), `assignin('base', ...)`. `fread` takes `'*uint8'`,
      `'uint8=>char'`, `'int16=>int32'` and the rest of MATLAB's precision forms,
      keeping the class (`fread` joined `numtypes.BUILD`); `fread(fid, Inf,
      '*uint8')` was refused. Fifteen help pages added; `addpath`, `nargin` and
      `fread` revised; the names left `matlab_names.py` and the "Not in Evans"
      page. **S**

- [x] **The edge probe, step 4 (first part): the release check and the review of the
      generic list, 2026-11-29** (Phase 6; the roadmap item stays open with a "left,
      by area" list; tests in `tests/golden/test_edge_probe.py` and at the end of
      `tests/golden/test_confident_liars.py`). *Release check:*
      `test_the_probe_finds_no_raw_errors_in_any_function` runs the probe over every
      function (730 functions, 18,956 calls, about 10 s) inside the normal suite and
      fails on any raw Python error. Probe: 3 raw errors at the start of the day
      (`complex(struct)`, `weekday(x, [1 2 3])`, and `eval('abc')` under `python -m
      pytest`, where `_caller_frame` mistook `<frozen runpy>` for MATLAB code), now
      0; generic 860 (682 distinct) to 847 (674). *Generic list:* mostly MATLAB's own
      errors; the inputs MATLAB accepts are fixed. **Wrong answers found:**
      `sprintf('%d', Inf)` was `inf`, `NaN` was `nan` (MATLAB: `Inf`, `NaN`, blank
      padded even with the `0` flag, `+Inf` with `+`), and `mat2str` wrote
      `[1 inf nan]` and `(1+2j)`; `min`/`max` of a matrix returned NaN when a column
      or row had one (`min([4 NaN; 1 5])` was `[1 NaN]`, MATLAB `[1 5]`; the cause:
      `argmin` ranks NaN first, only the vector path replaced it); `round` of a
      complex number dropped the imaginary part; `polyder`/`polyint` cast the
      coefficients to real (the imaginary parts dropped, with a Python
      `ComplexWarning`); `sort` of a char matrix returned it unsorted. **Crashes:**
      `inv(tf)`/`inv(ss)` (numpy "Cannot cast ufunc 'inv'"; now the inverse model),
      `roots(2+1i)`, `polyder(2+1i)`, `polyint(2+1i)`, `int2str(NaN)`,
      `int2str('a')`, `round('abc')`, `mod`/`rem` of complex (numpy's `ufunc` text;
      now "Argument must be real."), `max(A, [], dim, 'omitnan')`. Pages `inv`, `max`,
      `min`, `sprintf`, `sort`, `polyder` revised. **S**
- [x] **The edge probe, step 4 (second part): what MATLAB accepts and Evans refused,
      2026-11-29** (Phase 6; the roadmap item stays open with a shorter "left" list;
      tests at the end of `tests/golden/test_confident_liars.py` and in
      `tests/golden/test_lib_stats.py`). `max`/`min` take a vector `dim`
      (`max(A, [], [1 2])`, the first output only) and `'includenan'` (a NaN wins; its
      index is the first one). `cumsum`/`cumprod` take `'reverse'`/`'forward'`; new
      `cummax`/`cummin` (NaN skipped). `mode(x, 'all')` and `mode(x, [1 2])`.
      `linspace` with vector end points (one row per pair; MATLAB's doc for R2023a
      was not checked, see the roadmap). `repmat('ab', 2, 1)` is a 2-by-2 char
      matrix. `nonzeros('a b')` keeps the text. **New functions (19, each with a
      help page):** `range`, `rms`, `bounds`, `vecnorm`, `normalize` (zscore, range,
      center, scale, norm), `rescale`, `sec`, `csc`, `cot`, `asinh`, `acosh`,
      `atanh`, `sind`, `cosd`, `tand` (exact at multiples of 90 degrees), `expm1`,
      `log1p`, `cummax`, `cummin`. **Wrong answers found:** `max(NaN, 1)` was NaN
      (MATLAB skips NaN by default: 1; `np.maximum` propagates it, now `np.fmax`,
      and `'includenan'` keeps the old behaviour); `asin(2)` and `acos(2)` were NaN
      (MATLAB `1.5708 - 1.3170i` and `0 + 1.3170i`; numpy's real `arcsin` is NaN
      past 1, now the complex branch MATLAB uses). Pages `max`, `min`, `cumsum`,
      `mode`, `linspace`, `repmat`, `nonzeros` revised. Probe: 745 functions, 19,348
      calls to 764 and 19,880; 0 raw errors before and after; generic 859 (686
      distinct, 215 functions) to 852 (685, 216). The README test count is 6,696.
      Left: the Phase 4 item "Control and data functions the probe met". **S**

---

## 5. The 1.0 proposal (2026-11-11)

Written from the roadmap and the code for the Phase 6 item "a stated stability policy,
and a 1.0 once Phases 1–2 land" (Phases 0–4 were done by then). Leon decided it the same
day; the decisions and the policy are in the roadmap's 1.0 section, which is where they
stand now. Phase 8 was added to what blocks 1.0 on 2026-11-16. Kept here: the reasoning.

### What 1.0 would mean

1.0 says: *you can build on Evans without it breaking under you.* It is not a
claim that Evans does everything MATLAB does (the "Not in Evans" help page
says what it does not). It is a promise about what stays put.

### Must-have before 1.0 (proposed)

| Item | Why it should block 1.0 |
|---|---|
| **The stability policy above, in the README and site, plus a `.evx` round-trip test** across every example and a fixture file per past format (**done**: README and site "Stability" sections; `tests/golden/test_model_compat.py` with frozen fixtures in `tests/fixtures/models/`) | A promise nobody can check is not one. The format version exists; what is missing is a test that keeps old files opening. Small. |
| **A reference corpus of real MATLAB outputs** (Phase 6; also closes the open "search for more silent wrong answers" item in Phase 0) | "MATLAB-compatible" is the promise. It is currently backed by closed-form tests and reading MATLAB's documentation. A corpus run once on a licence turns it into a regression suite. Medium; needs a MATLAB licence to produce. |
| **Numeric array writes in place** (Phase 0, `a(k) = v` is quadratic) | The one known performance trap in ordinary loops; 10^4 writes take 0.4 s and it grows with the square. A 1.0 user who pre-allocates and fills a vector should not hit it. Medium. |
| **A startup-time and size budget** (Phase 6) | Cheap, and stops 1.x from slowly getting heavier (343 MB today). Small. |
| **Mac update path** (read the `.dmg` asset; notarisation is a separate question, below) | Today a missing Windows asset hides the update from Macs. That is a bug, not a feature. Small. |

### Can wait until after 1.0

- **Handle graphics** (`h = plot(...)`, `set(h, ...)`): large, additive, no
  compatibility risk for existing files or scripts.
- **Better block shapes, scope overhaul, subsystem leftovers, script pre-run for
  a model, MIMO `linearize`, a user block API:** all additive. The script pre-run
  adds fields to the model file, which is allowed under the policy.
- **Phase 5** (serial hardware, system identification, `dsolve`) and **Phase 7**
  (acausal modelling, FMU, `.slx` import, code-first models, browser build,
  extensions): each is a large separate product decision. None changes what 1.0
  promises.
- **Profiler, `publish`, git status in the file browser, the `B905` audit.**
- **Self-updating on macOS:** needs notarisation first.

The questions put to Leon, all answered by the decisions:

1. **Code signing before 1.0?** The Windows installer is unsigned on purpose. A
   1.0 that SmartScreen warns about reads badly, but the Certum certificate costs
   money and the user count is small. Sign for 1.0, or keep it unsigned and say so
   in the release notes?
2. **macOS notarisation before 1.0?** The Apple developer fee, and it is the
   prerequisite for Mac self-update. Is a Mac-first-launch warning acceptable at
   1.0? And an Intel build: only if someone asks?
3. **A Linux build (AppImage or `.deb`)?** CI already tests on Ubuntu. Is Linux a
   1.0 platform, or "runs from source" until later? The policy above would then
   name the platforms it covers.
4. **Does the reference corpus block 1.0?** It needs a MATLAB licence, which only
   you may have access to. If not, the MATLAB-compatibility promise is worded
   more softly ("where documented").
5. **How long do you guarantee `.fmdl` reading?** The proposal says all of 1.x.
   A shorter promise is cheaper to keep.
6. **Is the Python-side API (`evans.*`) part of the promise,** or console-only?
   The proposal leaves it out.
7. **Date or readiness?** 1.0 when the must-haves land, or on a date (a semester
   start, say) with whatever has landed?

---

## 6. Phase 8, the interface rework (from 2026-11-16)

Planned 2026-11-16 from a UI audit (research into comparable tools, a code inventory
and offscreen renders of every workspace) and two rounds of decisions with Leon. It
continued the UI redesign (part 3), and where the two disagree it is what was built.
Its open packages, decisions and rules are in the roadmap; the finished packages are
below, each with what was built and the decisions taken where the spec met the code.
The specs themselves are in git history.

### 8.0 What the audit found

Evans has the right skeleton: three workspaces on a rail (`ui/workspace.py`), a loop
summary bar (`ui/context_bar.py`), linked analysis panes (`ui/panes.py`), one window.
What is missing is what ties it together:

- No way to search for an action. Seven menus, one of them (Settings) with one item.
- Undo exists only on the Model canvas. A plant edit, *Apply as K₂*, a preset or a
  snapshot restore on Analyse cannot be undone.
- "Model" names two things: the block-diagram workspace, and the dock that edits the
  course loop (*Edit model*, View ▸ Model panel).
- Three saves: File ▸ Save session (Ctrl+S), the Model toolbar's Save (no shortcut),
  and the script editor's Ctrl+S, which shadows the first.
- The Apps menu opens three docks (LTI Viewer, Control System Designer, PID Tuner)
  that only make sense on Analyse but stay open over Model and Console and squeeze
  them. At default width they clip their own plots behind a horizontal scrollbar.
- The loop dock (`_model_dock`) docks to the left of the rail, so the rail ends up in
  the middle of the window.
- Cedric's panel exists only on the Console workspace, and the shrimp at the rail's
  foot opens the documentation, not Cedric.
- Blocks can only be added from the palette (double-click or drag). No keyboard path.
- No start screen. First launch shows one step response; examples and presets are in
  menus only. Nothing ties a model, its scripts and its figures together on disk.
- Plot defects seen in the renders (8.3).

### Finished packages

- [x] **R0 — Quick fixes, no structural change.** *sonnet.* **M**
  Small independent items, one batch, one full test run.
  - **Root locus range and ticks.** With the default plant `4/(s²+2s+4)` every branch
    lies on Re = −1. The pane's x-range collapses to about 1e-15, tick labels read
    `−1.0000000000000002` and the plot fills with bars. Find where the root-locus
    response sets its view range (`core/viewer.py` builds the data, `ui/apps/`
    `lti_viewer.py` `_paint` draws it; the Designer's `_draw_locus` in
    `ui/apps/designer_app.py` has the same risk). Fix: after computing the data
    bounds, if a span is under 1e-6 of the other axis's span (or under 1e-9
    absolute), widen it to match the other axis's span, centred. Add a test with
    this plant that asserts the x-range is at least 1 wide and every tick label is
    under 8 characters.
  - **Legend over the data.** In a small pane the legend covers the curve (seen on
    the root locus and Bode panes at 2×2). Place the legend in the corner with the
    fewest data points (count points in each quadrant of the view box), and when the
    pane is narrower than 360 px hide the legend if there is a single curve (the
    pane header already names the system).
  - **Bode label collisions.** The *peak*, *BW* and *ωc* annotations overlap when
    their frequencies are close. After placing them, sort by x and nudge each label
    up by one text height while it intersects the previous one.
  - **Examples open fitted.** `MainWindow.open_example` calls
    `self._sim_tab.load_model(...)` but not `fit_all()`; `_on_console_model` does.
    Call `self._sim_tab._canvas.fit_all()` after loading in `open_example`, and in
    `SimTab.load_model` itself so File ▸ Open gets it too. Fit after the page is
    shown (a zero-size view fits to nothing): if the Model page is not current,
    switch first or fit on the next `showEvent`.
  - **First launch opens 2×2.** In `evans/app.py` `main()` and wherever
    `restore_layout()` returns False, call `win.set_pane_layout(4)` (it uses
    `DEFAULT_LAYOUT` = step, Bode, root locus, metrics). `reset_layout()` also goes to
    2×2 instead of `set_layout_size(1, ("step",), (None,))`. Update the tests that
    assert one pane after a reset.
  - **Files dropped on the window open.** `MainWindow.setAcceptDrops(True)`;
    `dragEnterEvent` accepts only `event.mimeData().hasUrls()` with local files;
    `dropEvent` calls `self.open_recent(path)` per file (it already routes models to
    Model and scripts to Console). The canvas's own block drops use another mime
    type and must keep working (`ui/sim/canvas.py` `dropEvent`): test both.
  - **Model file shortcuts.** On the Model toolbar (`SimTab._build_toolbar`) the
    tooltips for Open, Save, Save As gain `(Ctrl+O)`, `(Ctrl+S)`, `(Ctrl+Shift+S)`.
    Do not set the shortcuts on those toolbar actions (two actions with one
    shortcut are ambiguous in Qt and neither fires). Instead make the File menu's
    actions dispatch on the current workspace, in new methods `MainWindow.file_open`,
    `file_save`, `file_save_as`:
    Analyse → `_open_session` / `_save_session`; Model → `self._sim_tab.open_model()`
    / `save_model()` / `save_model_as()`; Console → the script editor's own open and
    save (`ui/console/script_editor.py` defines Ctrl+N/O/S/Shift+S/W on the editor;
    when the editor has focus its shortcut wins, so check that pressing Ctrl+S with
    focus in the command window also saves the current script and does not raise an
    ambiguity). Rename the menu items to *Open…*, *Save*, *Save as…* and set their
    status tip from the workspace on `_on_workspace_changed` ("Save the loop",
    "Save the model", "Save the script"). Tests: one per workspace, patching the
    file dialogs.
  - **One verb.** "Apply to Architecture" (`ui/tabs/design_tab.py`), "Apply as K₂"
    (designer and PID tuner) and "Send to analysis →" (`ui/tabs/modern/`
    `modern_tab.py`) all become **Apply to loop**. Tooltips say which block changes
    ("Sets K₂ to this controller").
  - **Check the glyphs on a real screen.** The offscreen renders showed empty boxes
    for ω, ζ, ▾ and superscript minus. That is probably the offscreen platform's
    font database lacking the fallback faces named in `theme.py`
    (`SANS_FALLBACKS`, `MONO_FALLBACKS`). Run `python app.py` on Windows, look at the
    context bar (ωc), the Bode axis (10⁻¹), the *Characteristics* button and the
    Designer's *Set K for ζ* button. If any box shows on a real screen, replace the
    glyph with text the bundled fonts have, and add the string to the no-pictogram
    test. Write here what was seen either way.
  Done when: the items above have tests, `tests/golden/test_ui_layout.py`,
  `test_ui_smoke.py`, `test_canvas.py` and `test_apps_ui.py` pass.
  *Done 2026-11-18:* all items built, tests in `tests/golden/test_r0_quick_fixes.py`.
  Root locus: the panes draw through `LTIViewer`, so the range fix lives there
  (`_fit_degenerate`) and in the Designer's `_frame`, both via
  `plots.widen_degenerate_range`. Legend: `emptiest_corner` / `place_legend`, hidden
  under 360 px when it has one entry. Bode labels: `plots.separate_labels` (redone on
  resize, since text size is in pixels). `SimTab.load_model` fits at once and again on
  the next show if the page was hidden. A file dropped on the canvas is handed up by a
  `files_dropped` signal (a drop on the code editors still inserts the path as text).
  `app.main()` never called `restore_layout()`, so a saved layout was not coming back
  at launch; it now does, and opens 2x2 when nothing is saved.
  *Glyphs (checked without a screen, 2026-11-18):* with fontTools, Segoe UI has
  omega, zeta, superscript minus and subscript 2 but not the small down triangle
  (U+25BE); Consolas has all of them; Cascadia Mono lacks superscript minus; Arial
  lacks superscript minus and subscript 2; Archivo and Martian Mono have none of the
  Greek or the triangle. Painting each glyph with the theme's own font chain through
  the real Windows platform gave a non-blank, non-notdef image for omega, zeta, the
  triangle, superscript minus and subscript 2 in both sans and mono. No glyph was
  replaced. **A by-eye check on a real screen is still left for Leon** (R9 repeats it).
  *Added 2026-11-18 (Leon):* File ▸ New (Ctrl+N) dispatches like Open and Save
  (`MainWindow.file_new`): a default loop on Analyse (one undo step, "New loop"), an
  untitled model on Model (`SimTab.new_model`), a new script on Console, or a new live
  script when the Live tab shows (`LiveScriptEditor.new_document`). "Session" is gone
  from the File menu and the loop file dialogs: until R7, loops and files; then
  projects. R4's *New ▸* submenu builds on `file_new`.

- [x] **R1 — Undo for the loop, and an Edit menu.** *sonnet.* **M**
  - *Done 2026-11-18:* `ui/loop_undo.py` (`ReplaceLoop`), `MainWindow.change_loop`
    / `_after_loop_change` / `_loop_baseline`, Edit menu with a `QUndoGroup`,
    `tests/golden/test_loop_undo.py` (20 tests). `change_loop` takes `before` from
    the baseline, not from a fresh `session_dict`, so the Design tab, snapshot bar and
    Modern tab (which write `arch` before signalling) are covered; `mutate` is
    optional. The canvas swaps its `undo_stack` when you descend into or leave a
    subsystem, so `_sync_undo_group` (also run on `path_changed`) adds the live stacks
    to the group and drops the dead ones. "Undo: <text>" uses the group's
    `indexChanged` and `redoText()`. A new session is itself an undoable step
    ("New session"). The Model toolbar buttons keep working; only their shortcuts
    went. Ctrl+Z in the script editor still undoes typing (tested). Changed
    assertion: `test_title_bar.py` menu list now has Edit after File.

- [x] **R2 — The side panel.** *opus.* **L**
  The structural package. After it there are no `QDockWidget`s left except the app
  docks, which R3 removes.
  *Done 2026-11-18:* `ui/side_panel.py` (`SidePanel`, `page_with_panel`); each page
  is `[content | SidePanel]`; one `AssistantPanel` (`MainWindow._cedric_panel`)
  moved by `_place_cedric` on every workspace change; `LoopSource` and
  `ModelSource` are read-only `DescriptionSource`s (context origin
  `"description"`, no region, `apply` refuses); tests in
  `tests/golden/test_side_panel.py` plus the rewritten layout, Cedric, rail and
  history tests. Decisions where the spec met code it did not foresee:
  - **The window minimum would have grown.** The Console page's minimum was set by
    the Live tab's 1000 px button row, and the snapshot bar's status label asked
    192 px; a 240 px panel beside either broke the 1280 px budget. The Live
    buttons now sit in a `QToolBar` (overflow behind its arrow, as the Model
    toolbar does) and the snapshot status label takes no width. With every panel
    open the minimum is 1061×331, under 0.27.0's 1146×331 (the test pins that).
  - `SidePanel.is_open` is its own flag, not `isHidden()`: a child widget counts
    as hidden until its window first shows, so a fresh Analyse panel looked
    closed and then appeared. The width is the one asked for or last dragged
    (`splitterMoved`), never read back from the geometry, which lags a layout.
  - Ctrl+Shift+A stays a toggle (checked while the panel in view shows Cedric),
    so the Console tab bar's *Ask Cedric* button keeps working as before; the
    shrimp only opens. The panel's × closes it whatever the tab.
  - `ConsolePanel.show_history` cannot reach the side panel, so it emits a new
    `side_requested("history")`; `.workspace` and `.history` stay attributes.
  - `ContextBar.describe()` (summary plus PM, GM, ωc) feeds `LoopSource`, since
    `summary()` has no margins and its text is asserted elsewhere.
  - The Model panel's old 340 px cap is gone (default 320, minimum 240).
  - No `Workspace`-level setting was added: the three `side/<workspace>/…` keys
    are layout keys (cleared by Reset layout), and `modelPanel`/`cedricPanel`
    are migrated, then removed, on the first restore that finds them.
  Check by eye on a real screen: the Docs button and the shrimp at the rail's
  foot, the Live toolbar's overflow arrow at narrow widths, the side panels'
  tab bar and × in both themes, and dragging a panel wider then closing and
  reopening it.

- [x] **R3 — The Design tab; the three apps go.** *opus.* **L** Needs R1 and R2.
  *Done 2026-11-18:* `ui/design_panel.py` (`DesignPanel`), the Compare menu in
  `ui/panes.py` (`CompareOption`, `AnalysisPane.set_compare`/`tick_compare`,
  `PaneGrid.compare_options`), `MainWindow.show_design` / `_apply_design` /
  `_sisotool` / `_pidtuner` / `_ltiview`; tests in the rewritten
  `tests/golden/test_apps_ui.py` (45). Decisions where the spec met the code:
  - **No `compact` flag.** With the docks gone nothing wanted the full layouts,
    so `ControlSystemDesigner` and `PIDTuner` are compact-only (their Bode and
    step plots, *Apply to loop* and the tuner's plant/current/tuned overlay
    are deleted). The designer is one widget: locus (220 px), the rays check, a
    stack of two control pages (Gain, Compensator) and a readout; the panel's
    segmented control picks the designer's page or the tuner. The readouts
    are word-wrapped labels, not text boxes. `PIDTuner.set_plant` lost its
    `baseline` argument (only the deleted plots used it).
  - **Signals, not apply calls.** The designer emits `changed(what, final)`
    and the tuner `changed(final)` only for user gestures (never from
    `set_plant`/`set_compensator`/`set_kind`), and the panel throttles: a held
    slider or pole target applies at most every 50 ms, release applies once
    more. The designer's own drag timer became a 50 ms throttle (it was a
    60 ms debounce, so a steady drag never updated).
  - **Merge keys are per gesture**: `design-gain/<n>` and so on, `n` bumped
    after each final apply. With a fixed `design-gain` two separate drags in a
    row would have merged into one undo step.
  - **Re-reading the loop** happens in `DesignPanel.loop_changed`, called from
    `_after_loop_change` and `_on_console_executed`. Its own apply only marks
    the *other* half stale (a PID applied from the PID view re-reads the
    designer when you switch back). Hidden halves re-read when shown, and both
    halves are built on first show, not at launch (a quarter of a second off
    the startup budget).
  - **Reset** goes back to K₂ as it was at the tab's last non-spontaneous
    show (switching workspace and back counts as a new opening). It is its
    own undo step, "Design: reset", and the widgets follow it.
  - **`sisotool(G, C)`** loads G and, with C, writes C into K₂ in the same
    undo step ("sisotool"): with live apply a designer showing C while the
    panes showed another K₂ would be two truths. `pidtuner(G)` without a type
    now keeps the type chosen in the tab (`api.pidtuner`'s default `kind`
    became `None`); `pidtuner(G, 'pid')` sets it without applying.
  - **Compare.** Entries are keyed `("loop", Source)`, `("snapshot", label)`,
    `("system", name)`. A snapshot draws as *the pane's own system* of the
    snapshot's loop (its L in a Bode-of-L pane). `ltiview(...)` sets the first
    plot pane's Compare set to exactly the named systems and keeps them on
    offer in every pane; `ltiview` with nothing named compares G, L and T. A
    deleted snapshot drops out at the next refresh. Ticks ride along a 1/2/4
    re-layout (like sources) but are not saved.
  - **The pane minimum.** The Compare button would have widened every plot
    pane by its own width (116 px offscreen), so 1×2 and 2×2 with the side
    panel open would no longer fit 1280. The two header combos now elide from
    seven characters instead of twelve; the pane's minimum is exactly what it
    was (402 px offscreen) and the window's minimum is unchanged.
  - **Found: the root-locus pane could freeze.** `core.stability.
    marginal_gain` handed the axis-crossing equations to sympy with the
    coefficients as exact rationals; for a tuned PID times 1/(s+1)³ the
    rationals had huge denominators and the solve ran for minutes. Live apply
    made that one slider move away, so it now eliminates K and takes the real
    roots of one polynomial in ω numerically, polished by Newton (the
    textbook values still agree to 1e-9; `test_analysis_values.py`).
    `pid_tuner._settles` stays: the Model's tune dialog imports it.
  - Kept: `ui/apps/lti_viewer.py` (the pane renderer; its full mode is still
    used by `test_plot_readouts.py`), the *Design* workflow pane kind, and the
    console's "Apps" command group name.
  Changed assertions: `test_title_bar.py` (no Apps menu);
  `test_r0_quick_fixes.py` (the Design tab has no Apply button);
  `test_ui_layout.py` (no dock at all; the app-dock size and windows tests
  became Design-tab ones, the size one measured against the Loop tab
  because the context bar's width depends on the loop earlier tests left;
  `sisotool(G, C)` also sets K₂); `test_apps.py`
  (`pidtuner(G)` sends no kind). Check by eye on a real screen: the
  segmented control and the Design tab at the panel's 240 px minimum (the
  Gain page may scroll sideways there), dragging the pole target and the gain
  slider with four panes following, the Compare menus and their legends in a
  small pane, and the shortened header combos at 1280 wide.

- [x] **R4 — Menus, preferences, bottom bar, a slimmer context bar.** *sonnet.* **M**
  Needs R2 and R3.
  *Done 2026-11-18:* `ui/preferences.py` (`PreferencesDialog`,
  `preferences_dialog(window)`), `LoopStatus` and the elided, two-line-capable
  context bar in `ui/context_bar.py`, the four menus and the Plant menu in
  `MainWindow` (`_build_menus`, `_build_export_menu`, `_build_plant_menu`,
  `_build_status_bar`, `_sync_status_bar`), tests in
  `tests/golden/test_r4_menus.py` (33). Decisions where the spec met the code:
  - **File ▸ New stays the single per-workspace New** (Leon, 2026-11-18), not
    a "New ▸" submenu; Open, Save and Save as dispatch as in R0. R7 makes the
    submenu. Autosave is no longer a menu: `MainWindow` keeps
    `_autosave_enabled` / `_autosave_interval` (read from `recovery`), and
    `set_autosave` is the one place they change.
  - **Export ▸ is a File submenu** with the six items unchanged; the PNG item
    is *Export pane as PNG…* on Ctrl+Shift+E and still saves the whole pane
    grid, as before. Ctrl+Shift+P is free for R5.
  - **Block palette (Ctrl+B)** was a Model-toolbar action only. The shortcut
    moved to View ▸ Block palette (two actions with one shortcut fire
    neither); the toolbar button stays. `SimTab.palette_changed` keeps the
    menu check in step. The shortcut works on any workspace but only the
    Model has a palette to show.
  - **Preferences** is one non-modal dialog (`MainWindow.preferences_dialog()`
    builds it once, `show_preferences()` shows it), a form of three groups,
    every control applied at once and an accessible name on each. Its
    controls follow changes made elsewhere through `sync()`, which the
    window's setters call. The theme combo goes through `choose_theme`; a
    declined restart puts the old choice back. The integrated title bar shows
    the saved preference (it stays unticked and disabled off Windows). New
    persist keys, with getters and setters that refuse a bad value:
    `startup/show` (`start` default, `reopen`; nothing reads it until R8) and
    `model/scopeOpensIn` (`window` default, `panel`; R6 reads it).
  - **Edit** has Undo, Redo, *Send loop to the console*, Preferences… (Ctrl+,
    with `QAction.PreferencesRole`). `keys.label` now rewrites `Ctrl+,` and
    `Ctrl+/` for the Mac. Keyboard shortcuts (Ctrl+/) is omitted until R5.
  - **Bottom bar.** `LoopStatus` (lamp, PM, GM, ωc) is built by `ContextBar`
    (`ContextBar.status`, so `verdict`, `summary()` and `describe()` still
    work) and put in the status bar by `addPermanentWidget`, visible on
    Analyse only. The verdict note is the lamp's tooltip. The Console shows
    *Idle* / *Running* from a new `ConsolePanel.run_state_changed(bool)`,
    emitted for typed commands and for scripts (`_begin_run` / `_end_run`).
  - **The context bar is slimmer and cannot widen the window.** G(s) and
    K₂(s) are elided labels (`text()` and the tooltip stay whole) in a box
    that goes beside each other when both fit and stacks otherwise. That is
    what brought the R3 case (a wide loop needing 1284 px) back inside
    1280×720: the labels used to ask for their full text width. The Plant
    button is a `QToolButton` with an instant popup (Qt draws its arrow; no
    glyph in the label).
  Changed assertions: `test_title_bar.py` (four menu titles; the title-bar
  toggle is read from the dialog); `test_block_shapes.py` and `test_theme.py`
  (the classic-boxes and theme controls are the dialog's); `test_recovery.py`
  (autosave on/off and interval are the dialog's); `test_update.py` (Check for
  updates automatically is no longer in a menu, it is in the dialog);
  `test_ui_layout.py` (the margin labels are `_context.status._pm`; the
  snapshot-bar action is `_act_snapshot_bar`, and the dialog follows it).
  Check by eye on a real screen: the Plant button and its arrow, the context
  bar going from one line to two as the window narrows, the lamp and margins
  in the status bar in both themes, the Preferences dialog's look, and
  Ctrl+, and Ctrl+Shift+E from each workspace.

- [x] **R5 — Search: the command palette, and the shortcut sheet.** *sonnet.* **M–L**
  Needs R4.
  *Done 2026-11-18:* `ui/search.py` (Qt-free: `Entry`, `score`, `rank`, `remember`;
  `tests/test_search.py`, 16), `ui/search_registry.py` (`collect(window)`),
  `ui/search_popup.py` (`SearchPopup`), `ui/shortcuts.py` (the sheet), the title-strip
  field in `ui/titlebar.py`, `MainWindow.show_search` / `toggle_search` /
  `show_shortcuts` / `show_pane_kind`, `PaneGrid.active_index`, and
  `tests/golden/test_search_ui.py` (36). Decisions where the spec met the code:
  - **Scoring** is a subsequence match with the best alignment (a small DP over the
    matched letters): +4 at the start of the text, +2 at a word start (also camelCase),
    +2 for a letter right after the previous one, a small gap and length penalty.
    `rank` groups current workspace, global, other workspaces; empty query puts the
    recent entries first. `search/recent` holds 20 ids (`persist.search_recent`).
  - **Menu entries** come from walking the menu bar; ids are the action's object name
    when set (Undo, Redo, Search, Keyboard shortcuts) and otherwise a slug of the path
    (`file.save_as`, `file.export.model_diagram`). The *Open recent* and *Examples*
    submenus are skipped in the walk (`searchSkip` property): their files and models
    have entries of their own ("Open: x.m" under *Recent*, "Example: ..."), so every
    action still appears once. Workspace-specific actions carry
    `action.setProperty("workspace", ...)`: Export (analysis ones Analyse, model ones
    Model), Send loop, Snapshot bar, Block palette.
  - **Where R3/R4 moved things:** "Design tabs" are the Design panel's Gain ·
    Compensator · PID (`Design: PID` calls `show_design`); presets are the Plant menu's
    seven, listed from `MainWindow._PRESETS`; there is no separate go-to-workspace entry
    because View already has the three workspaces.
  - **Help pages** ("Help: bode", 540 of them) belong to Console for ranking but do not
    switch workspace: the help window is its own window. Everything else of another
    workspace switches first.
  - **Active pane:** `PaneGrid.active_index` follows a mouse press anywhere inside a
    pane (one application-level filter in the grid that reacts to presses only; clamped
    when the layout shrinks). There is no visual marker for the active pane yet; *Show
    Bode* reports "Pane 2: Bode" in the status bar.
  - **Popup:** a child of the window, plate 560 px (window less 32 if smaller), top 48 px
    under the window's top, selection in the tab bars' plate with signal-yellow text, 2 px
    frame and a hard 4 px offset shadow painted by the widget. A press on the title-strip
    field toggles it rather than closing and reopening. A failing entry shows in the
    status bar, not a trace. The palette and the registry are built on first use, so
    startup is unchanged.
  - **Title strip:** `TitleBar.search_button` (a flat button dressed as a field, at most
    280 px, minimum width 0 so it never widens the window; shown from 900 px; the real
    window's own minimum is wider, so that rule is tested on a bare strip). `region_at`
    reports it as client.
  - **Shortcut sheet:** Help ▸ Keyboard shortcuts (Ctrl+/) is non-modal and built from
    `collect(window, for_sheet=True)` (disabled actions stay, Undo and Redo keep fixed
    names) plus `shortcuts.EXTRA_KEYS`; the same content is the help guide
    `help/pages/shortcuts.md` (a guide, in `help.GUIDES`; linked from the index). A test
    fails when a shortcut is missing from the page; regenerate it with
    `shortcuts.markdown(collect(window, for_sheet=True))`. Added Ctrl+` to the fixed
    list, and Shift+F5 is not listed (F5, F10, F11 as the spec asks).
  Changed assertions: `test_r4_menus.py` (the View menu now starts with Search…; the Help
  menu has Keyboard shortcuts; `test_ctrl_shift_p_is_left_for_search` became
  `test_ctrl_shift_p_belongs_to_search_alone`); the README test count. Check by eye on a
  real screen: the popup in both themes (the selected row, the muted section, the mono
  shortcut), the field in the title strip with the integrated title bar, Ctrl+K and
  Ctrl+Shift+P from each workspace including the script editor, and the sheet.

- [x] **R6 — Canvas quick insert; scope dock option.** *sonnet.* **M** Needs R2 (for
  the side panel) and R4 (for the preference); may run beside R5 or R7.
  *Done 2026-11-18:* `ui/sim/quick_insert.py` (`QuickInsert`, `rank`, `catalog`),
  the three ways in on `SimCanvas` (`open_quick_insert`, `mouseDoubleClickEvent`,
  `_starts_quick_insert`, `_add_connected`), `ScopeView` split out of `ScopeWindow`
  in `ui/sim/scope_window.py`, `SimTab.show_scope` / `dock_scope` / `undock_scope` /
  `docked_scopes`, and `SidePanel.add_tab(before=)`, `remove_tab`, `set_title`.
  Tests: 14 new in `tests/golden/test_canvas.py`, 13 in `test_scope_windows.py`,
  1 in `test_side_panel.py`. Decisions where the spec met the code:
  - **Alt keeps the armed wire, not a cancel.** The spec says today's release on
    nothing "cancels" the wire; it does not, it leaves it armed for the second click
    of click-click wiring (`test_releasing_on_empty_space_keeps_the_wire_armed`).
    Alt on the release gives exactly that, and a plain release after a drag of at
    least 12 px opens the popup. A release on the start port, or within 12 px of it,
    is a click and stays armed.
  - **There was no standing wiring hint.** Only the status line while wiring. The
    canvas now has `HINT` ("Double-click or type to add a block. Drag from a port to
    wire it.") as the viewport tooltip, and the wiring status line adds "drop it on
    empty canvas to add a block (Alt: keep it)".
  - **Popup:** 220 px plate over a field and at most eight rows, in the search
    popup's look (2 px frame, hard 4 px shadow, plate-coloured selection). Empty query
    lists Step, Gain, Sum, Integrator, TransferFcn, Scope, ... first; otherwise
    `search.score` on the type name, then on "category name" at a 20 point penalty.
    A wire dropped from an output lists types whose default block has an input, and
    the reverse. Row click, Enter insert; Esc and a press anywhere else cancel (the
    wire too).
  - **Placement is local and snapped:** a plain insert goes at the point (grid-snapped,
    as `add_block` always does); a dropped wire puts the new block's first matching
    port within half a grid step of the drop point (port offset read from a probe
    `BlockItem`). Block and `Connect` are one macro, "Add connected block". A wire
    from an input that already has a wire is refused with a status message.
  - **Typing** opens the popup for one printable character without Ctrl/Alt/Meta
    (Shift allowed, space not) when no wire is armed and no input-method item has
    focus. The new branch sits last in `keyPressEvent`, after Esc, Delete/Backspace,
    Copy, Paste and Select all, so none of them changed.
  - **Scope:** `ScopeView` (plot plus a Dock/Undock button) is what moves; a
    `ScopeWindow` is a window around one. Docking adds a tab `scope:<path>` titled
    "Scope: <title>" before Cedric, opens the panel and selects it. A double-click
    raises a scope where it already is (window or tab) and otherwise obeys
    `model/scopeOpensIn`; `open_scope_window` on a docked scope undocks it.
    `close_scope_windows` also removes docked tabs; a run redraws both.
  Check by eye on a real screen: the popup's look in both themes, its position near
  the view's edges, a dropped wire (rubber wire visible behind the popup), typing
  with the mouse outside the canvas (opens at the centre), and docking a scope with
  curves on screen, then dragging the panel wider.

- [x] **R6b — Fixes from Leon's review of R2–R5 (2026-11-18).** *sonnet.* **M**
  Leon ran R5's build. Search, the menus, Plant, the lamp and margins, the side
  panels and Cedric were approved. These five things were not:
  *Done 2026-11-18:* `ui/search_field.py` (`SearchField`: a 32 px button in the signal
  yellow with a 2 px frame, `#WorkspaceSearch` in `theme_qt.py`) is in the context bar
  (`ContextBar.search_button`, between G/K₂ and *Plant*), floating over the canvas
  (`sim/arrange.py` `FloatingSearch`, centred, 55 % opaque, clear of the arrange panel)
  and in the Console's tab-row corner beside *Ask Cedric* (240 px there, 360 px at most
  elsewhere). `MainWindow.search_fields()` lists the three; each toggles the palette and
  is ignored by its outside-click rule. The title strip lost the button, its constants
  and the `region_at` case. *Design* button in the context bar; **Edit loop and Design
  both toggle** (close the Analyse panel when it already shows that tab:
  `toggle_loop_editor`, `toggle_design`; `show_*` still only open, for the console
  commands). The designer's locus and the PID page's plot take the free height (minimum
  220 px, no stretch spacer below, the Gain/Compensator stack is only as tall as the view
  in sight). The PID plot is a compact `LTIViewer` (the panes' renderer): Step shows the
  closed loop T, Bode and Nichols show the open loop L, redrawn at most every 50 ms and
  only while in sight; an infeasible target leaves the last plot, as it leaves K₂. The
  Loop tab's diagram stretches (150 px minimum, cap gone), the editor keeps its natural
  height. Model: one selected block reopens a closed panel on Properties (not several,
  not while `rubberBandRect()` is set); `PropertiesTab` is the 28 px vertical tab
  (`‹PROPERTIES`, one letter per line), shown only while the panel is closed, under the
  arrange panel at the right edge. A docked scope tab lives inside the panel, so the
  tab (shown only while it is closed) cannot meet one. Check by eye: the yellow field
  in both themes, the context bar at 1280 px with the panel open (the field shrinks
  first), the vertical tab on a short canvas.

- [x] **R6c — Search field redone; two small layout fixes (Leon's review of R6/R6b,
  2026-11-19).** *sonnet.* **M** Leon approved the Design button, the Design and PID
  layouts, quick insert, two-click wiring, the shortcut sheet, Preferences and Export.
  He rejected the R6b search fields ("the buttons look so bad"; the palette "just kind
  of appears" instead of growing from what was clicked). His decisions, asked and
  answered; do not reopen them:
  - **One field, centred in the window's title strip** (between the menu bar and the
    caption buttons, horizontally centred on the window, like a command centre).
    Same place on every workspace. Remove the three per-workspace `SearchField`s from
    the context bar, the Model canvas and the Console tab row. The field must be a
    client area in `TitleBar.region_at` again (R5 had this; `test_title_bar.py`).
    Where there is no integrated title bar (macOS, Linux, or the preference off), the
    same field floats top-centre over the current workspace's content instead.
  - **Look at rest: Model's R6b style everywhere.** Semi-transparent (about 55 %),
    no fill, thin frame, muted text "Search…" left and the shortcut
    (`keys.label("Ctrl+K")`) right in the mono face. Yellow (signal) 2 px frame on
    hover and while open. Theme tokens only.
  - **Opening: the field becomes the input.** On click or Ctrl+K/Ctrl+Shift+P the
    field itself turns into the text box in place, widening symmetrically around its
    own centre to the palette width (about 120 ms, `QPropertyAnimation` on geometry;
    no animation when the platform asks for reduced motion if that is detectable),
    and the result list drops down directly under it, attached. Esc reverses it.
    Ranking, recency and behaviour of `ui/search.py` / `search_registry.py` are
    unchanged.
  - **Loop tab:** R6b let the diagram take all spare height, which put the block
    editor too low. Balance between R6b and before: give the diagram a stretch
    factor so it takes roughly the upper 45 % of the free height (minimum 150 px),
    the editor directly below, the rest below the editor.
  - **Scope Dock button:** inline with the scope's Export button on the scope
    toolbar row, not on its own line (`ScopeView`, R6).
  Tests: the field is centred in the title strip on every workspace and is client
  area; the fallback field when the integrated title bar is off; clicking or Ctrl+K
  turns it into the input with the list under it (final geometry); Esc restores it;
  no per-workspace fields remain; the Loop tab split; the Dock button shares the
  Export row; window minimum size unchanged.
  *Done 2026-11-19:* one `SearchField` (`ui/search_field.py`, a child of the main
  window, `MainWindow.search_field`) replaces the three; the context bar, Model
  canvas (`FloatingSearch`) and Console tab row lost theirs, as did the
  `#WorkspaceSearch` style. In the integrated title bar it sits at
  `TitleBar.search_rect()` (centred on the window, 24 px, at most 360 px, 16 px clear
  of the menus and the caption buttons, hidden under 140 px); the title text is
  elided before it, and the field and the open palette register with
  `TitleBar.add_client_overlay`, so `region_at` calls them client area. Without the
  integrated bar it floats top-centre over the central widget. At rest: 1 px ink
  frame at 55 % opacity, no fill, "Search…" and `keys.label("Ctrl+K")` in the mono
  face; hover and open: full strength, 2 px signal frame. `SearchPopup.open_with`
  takes an `anchor` (the field's rectangle): the input sits over the field and the
  plate widens about the field's centre to 560 px in 120 ms (a `QVariantAnimation`
  on the plate width, list attached below, signal-yellow frame), Esc or a choice
  narrows it back. `popup.animate` is False under the offscreen platform (the tests;
  a test of the animation sets it True) and `finish_animation()` jumps to the end;
  reduced motion is not detected (Qt has no portable query). Loop tab: the diagram
  has stretch 45 and a trailing stretch 55 sits below the editor
  (`LOOP_DIAGRAM_SHARE`). The scope's Dock/Undock button is a `QPushButton` on the
  scope's toolbar row after Export…; before a run (the message page) it sits on a
  row of that page instead, so it is always reachable. Check by eye on Windows: the
  field next to the menus at 1280 px and while the window is dragged narrow, the
  animation, and a click on the field and on the open palette over the caption.

- [x] **R6d — Simulations run off the UI thread.** *opus.* **M–L** Leon,
  2026-11-19: a long Model run freezes the window, and a click during it brings up
  "Not responding". Decision (asked and answered): **run in the background, model
  locked.** The run moves to a worker thread (`QThread` or a worker object; the
  solver and compile code are pure Python and must not touch widgets), so the window
  keeps repainting and stays usable. During a run the canvas, the block inspector and
  model edits are read-only (no moves, wiring, parameter edits, undo/redo of the
  model, quick insert), with a clear running state: the toolbar's Run becomes
  **Stop**, the bottom bar shows "Running" and progress if the solver reports it.
  Analyse and Console stay usable; console commands that touch the running model
  (`sim`, `set_param` and the like) wait or refuse with a clear message. Scopes
  update as now (results delivered by signal to the UI thread). Stop cancels
  cleanly between solver steps. Model scripts that run before a run (model scripts,
  0.26.0) still run on the console as now, before the worker starts. Closing the
  model or quitting during a run asks or stops it first. Tests: the UI thread stays
  responsive during a long run (an event posted during the run is processed), edits
  are refused while running and allowed after, Stop ends the run, results and scopes
  match a run made the old way, quit during a run, an error in the worker reaches
  the user as now.
  **Decided 2026-11-20: start with a diagnosis.** Step one is to profile a long run
  and find what freezes the window; the decided behaviour above then applies to
  whatever the diagnosis shows is left to build. Add a test for the cause found.
  *Found 2026-11-19 (documentation audit):* the solver already runs
  on a `QThread` (`SimTab.run_simulation` moves a `_Worker` to `self._thread`), with
  a progress bar and a Stop button, and has since before 2026-10-27; Run and Stop
  are already separate buttons. So the freeze is not the run sitting on the UI
  thread. Likely causes to measure first: the pure-Python solver holding the GIL so
  the UI thread rarely gets to run; `compile_model` and the before-run scripts,
  which run on the UI thread before the worker starts; or a flood of progress
  signals. The decided behaviour (model locked, Analyse and Console usable) still
  stands; what is left to build may be smaller.
  **Diagnosed 2026-11-23:** the cause is GIL starvation. The solver thread is pure
  Python and numpy; at the default 5 ms switch interval the UI thread waited up to
  2.6 s (7.4 s in a 3000 s run) for the GIL. The compile step, the progress signals
  (already throttled to 0.1 s) and drawing the result (10 to 30 ms) are not the
  cause on `course_loop()`. Fixed: `sim_tab.RUN_SWITCH_INTERVAL` (0.5 ms) is set
  while a run lasts and restored after; longest stall 80 ms.
  `tests/golden/test_run_responsive.py` tests only the setting (shortened for a
  run, restored after): a test of the stall itself did not fail at 5 ms on a 300 s
  run, and in the full suite its first heartbeat swallowed 13 to 18 s of work that
  earlier tests had left queued, so it was removed. Most of the starvation seen was at
  the start of a run (first UI gap 1.4 to 2.6 s at 5 ms); later gaps were 60 to 350 ms.
  **Built 2026-11-23: the lock** (`tests/golden/test_run_lock.py`). While
  `SimTab._thread` is set the canvas is read-only (`SimCanvas.locked`: no moves,
  wiring, delete, paste, quick insert, parameter dialogs, align; undo/redo refused
  by `_LockableStack`, Edit > Undo greyed in the main window), the inspector and the
  stop time / solver / step controls are read-only, and a refused edit says so in the
  bottom bar. The lock lifts in `_teardown_thread` (finish, Stop, error). Console:
  `sim`, `open_system`, `set_param`, `add_block`, `delete_block`, `add_line`,
  `delete_line` refuse with a message while a run is on (`lib_sim`). Replacing the
  model (New, Open, example, recent, console double-click, quit) asks "Stop it and
  continue?" via `SimTab.settle_run`, called from `settle_unsaved`. Run and Stop stay
  two buttons (decided: not reworked). Not checked: a heavy model, a stiff solver, and the lock by eye
  in the running app (tests only); R9's hardening pass covers the by-eye check.

- [x] **R7 — Projects as folders.** *opus for the core and the decisions, sonnet for
  the rest.* **L** Needs R4.
  - **What a project is.** A folder containing one project file,
    `<name>.evproj`, and ordinary files. *New project* creates:
    ```
    MyProject/
      MyProject.evproj
      loop.json        the Analyse loop (core/session.py's session dict)
      models/          .evx block diagrams
      scripts/         .m and .mlx
      figures/         exported figures
      data/            .mat, .csv
    ```
    Only the project file and `loop.json` are required; the subfolders are a
    starting layout, and files anywhere in the folder belong to the project.
    The project file is JSON:
    `{"format": "evans-project", "version": 1, "name": "MyProject",
      "loop": "loop.json"}` and nothing else. Window state, open tabs and the like
    are **not** stored in it (they would make every project dirty in git); they go
    in `QSettings` under `projects/<key>/...`, where `<key>` is the same path key
    `persist._key(path)` builds for recent files.
  - **Qt-free core, `evans/project.py`** (top-level module, so no new package and
    no CODEMAP package line; add it to the "Where to look for" list instead):
    `Project` dataclass (`root: Path`, `name`, `loop_file`), `create(folder, name)
    -> Project` (refuses a folder that already holds a `.evproj`, creates the
    layout, writes a default loop), `load(path) -> Project` (accepts the folder or
    the `.evproj`; a newer `version` is refused with a message naming both
    versions, as `sim/model.py` does for models; unknown keys are kept on save),
    `save(project)`, `find(path) -> Path | None` (walks up from a file to the
    nearest folder holding a `.evproj`), `files(project) -> list[Path]` (models,
    scripts, live scripts, data and figures, skipping dot-folders, `__pycache__`
    and anything over 5,000 entries). Writes go through a `.part` file swapped in,
    as model saves do. Tests in `tests/test_project.py`, with a frozen fixture
    project under `tests/fixtures/projects/v1/` that must keep loading (same rule
    as the model fixtures).
  - **Opening a project** (`MainWindow.open_project(path)`): settle unsaved work
    first (`confirm_quit`'s helpers: `_settle_model`, `_settle_live`, the script
    tabs); load `loop.json` into the architecture through `change_loop` and clear
    the loop undo stack; set the console's folder to the project root and put
    `scripts/` on its search path (the runtime's `folder` and `path`,
    `console/matlab_runtime.py` around `self.path`; `MainWindow._build_console`
    shows how they are read); reopen what this project had open last time (scripts,
    the model, the workspace, pane layout) from `projects/<key>/...`; set the
    window title to "<name> — Evans"; add the project to recent files.
    `open_recent` and the file-drop handler route a `.evproj` or a folder holding
    one here.
  - **Closing and saving.** With a project open, Save on Analyse writes
    `loop.json` in place without asking (and marks the loop saved); Save as…
    still exports a copy anywhere. File dialogs for models, scripts, figures and
    data start in the matching subfolder if it exists. On quit and on
    *Close project* the per-project window state is written.
  - **A loop "unsaved" mark.** There is none today. Keep the session dict written
    at the last save or load and compare (the same idea as `SimTab.mark_saved` /
    `is_unsaved`); show `●` after the project name in the title while the loop
    differs, and include the loop in `confirm_quit` when a project is open.
    Without a project the loop is scratch and is never asked about, as now.
  - **Files tab.** The Console side panel gains a first tab **Files** (a
    `QTreeView` over `QFileSystemModel` rooted at the project folder, name column
    only, dot-folders hidden); on Model and Analyse there is no Files tab (the
    palette and R8's Start page reach files from there). Double-click opens a file
    where it belongs (`open_recent`). Context menu: Open, Reveal in the file
    manager, Rename, Delete (to the recycle bin where the platform has one; ask
    first), New script, New model, New folder. With no project open the tab shows
    an empty state: "No project open" and a *New project…* and an *Open
    project…* button.
  - **File menu:** New ▸ Project…, Script, Model, Loop; Open project…; Close
    project. The palette (R5) lists the project's files under a "Project" section.
  - **Without a project** everything behaves as before this package. Old session
    `.json` files keep opening through Open… on Analyse.
  - **Console commands:** `cd`, `pwd` and relative paths in `load`, `save`,
    `open_system` must agree with the project root; test `open_system('name')`
    finds `models/name.evx` (see `find_model_file` in `sim/model.py`; add the
    project's `models/` to where it looks).
  - **Installer and bundle:** register `.evproj` beside `.evx`
    (`packaging/evans.iss`, task `modelassoc`; the macOS bundle's document types in
    `packaging/evans.spec`), and make `app.py`'s file arguments and the macOS
    FileOpen handler (`_file_arguments`, `_finder_files` in `evans/app.py`) open
    it.
  - **Recovery:** `ui/recovery.py` already saves unsaved scripts and the model;
    add the loop when a project is open.
  - Tests (`tests/golden/test_project_ui.py`): create, close, reopen restores the
    loop, the open script and the workspace; Save on Analyse writes `loop.json`;
    the unsaved mark; opening a project with unsaved work asks; a file dropped on
    the window; `open_system` by name; the fixture project loads.
  **Built 2026-11-28** (core: `evans/project.py`, `tests/test_project.py`, fixture
  `tests/fixtures/projects/v1/Pendulum/`; window: `MainWindow.open_project`,
  `close_project`, `new_project`, `save_project_loop`, the Files tab in
  `ui/project_files.py`; tests `tests/golden/test_project_ui.py`). Decisions taken
  while building, and what is left:
  - **`cd` still lasts one run** (the Phase 1 item stays open). With a project open, a
    line typed at the console starts in the project folder where it used to start in
    Evans's own folder (`Runtime.folder`: `cd`'s, then the script's, then
    `project_root`, then the process's); a script run still starts in its own folder.
    The project is kept on the interpreter (`Interpreter.set_project`), so a runtime
    that `clear` replaces starts in the project too. `open_system` and `load_system`
    by name also look in the project's `models/` after the current folder and the path.
  - **"Reopen the workspace"** was read as the workspace in view (Analyse, Model or
    Console). The console's variables are not saved with a project.
  - **Opening or closing a project replaces the open documents.** After unsaved work
    is settled, the script tabs, the live script and the model are closed
    (`ScriptEditor.close_all_settled`, `new_document(settle=False)`,
    `new_model(settle=False)`), so a discarded document is not asked about twice
    and the next project starts with only its own files.
  - **Ctrl+N stayed** and still makes the workspace's own kind; it lives on the
    window now that File ▸ New is a submenu (Project…, Script, Model, Loop).
  - **The settings key** is `projects/<key>/state`, one JSON value; `<key>` is
    `persist._key` of the folder with its slashes turned into `|`, since QSettings
    would make a group of every folder on the path.
  - **The default loop** of a new project is the window's (G = 1/(s + 1), the rest
    unity), not `CourseArchitecture()`'s.
  - **The palette** lists the project's documents under "Project"; files are found by
    `project.files` (models, scripts, live scripts, data, figures).
  - Not done: renaming a file in the Files tab does not retitle a tab that has it
    open; the Files tab, the title mark and the installer's `.evproj` association were
    not checked by eye in the running app or an installed build (tests only; R9's
    hardening pass covers the by-eye check).

- [x] **R8 — Start page.** *sonnet.* **M** Needs R7.
  - **Where it lives.** A fourth page in the `WorkspaceStack`, reached from a
    **Start** button at the top of the rail (house icon; add `workspace-start` to
    `ui/iconset.py`'s SVGs) with shortcut Ctrl+0. Implement it by adding
    `START = "Start"` as the **first** member of `Workspace` and replacing the
    index arithmetic in `Workspace.shortcut` with an explicit table (Start Ctrl+0,
    Analyse Ctrl+1, Model Ctrl+2, Console Ctrl+3). Then grep for every
    `list(Workspace)`, `for ... in Workspace` and `Workspace(saved)` and check each
    (the rail builds buttons in enum order, which is what is wanted; the View menu
    lists them; `restore_layout` reads a saved name). Start has no side panel, no
    undo stack and an empty bottom bar.
  - **Content** (`ui/start_page.py`), one scrollable column, at most 880 px wide,
    centred:
    - a title row: the Evans plate and the version (`evans.__version__`, read, not
      copied);
    - **Begin with a transfer function:** two fields, numerator and denominator
      (the same parser the Loop tab's block editor uses in *Coefficients* mode),
      and an *Analyse* button that sets G through `change_loop` and goes to
      Analyse. A parse error shows under the field in the hold colour, saying what
      is wrong and giving an example (`1` and `1 2 4`);
    - **Projects:** *New project…*, *Open project…*, then up to eight recent
      projects (name, folder in the muted colour, a mark if the folder is gone);
    - **Recent files:** up to eight models and scripts (`RecentFiles`);
    - **Examples:** one card per example model (`evans.examples.examples()`):
      title, the one-line summary, and a small picture of the diagram. Render the
      picture once per example with the canvas's existing diagram export
      (`ui/sim/export.py`) into a `QPixmap` at 240×120 in the current theme, cached
      in memory; if rendering fails show the card without a picture. Clicking
      opens the example as *File ▸ Examples* does (`open_example`);
    - **Preset plants:** the seven presets as a row of buttons; each loads the
      plant and goes to Analyse;
    - a line of links: Documentation, Keyboard shortcuts, What is new (the
      changelog's section for this version).
    Cards are rectangles with the 2 px frame; nothing floats, nothing is centred
    except the column itself. It must fit 1280×720 without horizontal scrolling
    and stack to one column under 900 px.
  - **Turn the *On launch* preference back on:** it is hidden until this package
    (`ui/preferences.py`, `SHOW_STARTUP_CHOICE = False`, set 2026-11-19 for the
    0.28.0 release); set it to True and drop the test that asserts it is hidden.
  - **When it shows.** At launch: if `startup/show` is `start` (default), or
    nothing was open last time, show Start; with `reopen`, reopen the last project
    or the last workspace. Files given on the command line skip it.
    `evans/app.py` decides after `restore_layout`.
  - Tests (`tests/golden/test_start_ui.py`): a valid and an invalid transfer
    function; every example card opens its example; a missing recent project is
    marked and removed when clicked; Ctrl+0 to Ctrl+3; the startup preference both
    ways; `tests/test_startup_budget.py` still inside its budget (render the
    example pictures lazily, after the window is shown, if it is not).
  **Built 2026-11-29** (`ui/start_page.py`; `Workspace.START` and the explicit shortcut
  table in `ui/workspace.py`; `MainWindow.begin_with`, `apply_preset`,
  `apply_startup`, `open_documentation`; `scene_pixmap` in `ui/sim/export.py`;
  `RecentFiles.stored` and `remove`, `persist.last_project`; tests
  `tests/golden/test_start_ui.py`). Decisions taken while building, and what is left:
  - **The icons are files**, not entries in `iconset.py`: `ui/icons/workspace-start.svg`.
  - **Start is added to the stack last**, so Analyse stays the page the stack and the
    rail open on; the rail still builds its buttons in enum order, Start first.
  - **Every `Workspace` loop was checked.** The side-panel dictionary has no Start entry
    (`MainWindow.side_panel` is None there; the View menu's *Side panel* is greyed;
    *Cedric* from Start moves to Analyse first). The file actions (New, Open, Save)
    behave as on Analyse. A project's saved workspace is not restored if it is Start.
    The tests that looped over every workspace for its panel now loop over the ones
    that have one (`PANELLED`, `win._side_panels`).
  - **Coefficients accept spaces or commas.** The block editor's *Coefficients* mode
    wants commas, but the spec's example is `1 2 4`; the Start page splits on both.
    It also refuses an improper G (numerator of higher degree) and a zero denominator,
    each with a message under its field. *Analyse* changes G only (the presets also
    reset K2, as they do from the Plant menu).
  - **Recent projects are read unpruned** (`RecentFiles.stored`), because `paths()` forgets
    a missing file and the page must show it marked. A click on a missing one removes it.
  - **Reopen** needed to know the last project, which nothing stored: `startup/lastProject`
    is written on a clean quit and cleared when none is open. With a reopened project and
    no workspace of its own, Analyse is shown, never Start.
  - **The example pictures** are drawn by a throwaway `SimCanvas` and `scene_pixmap`, one
    per turn of the event loop after the page is first shown, cached per example and theme
    ground. The startup budget is unchanged: the budget script never shows Start.
  - **Preferences:** `SHOW_STARTUP_CHOICE` is True; the test that asserted the row hidden
    now asserts it shown.
  - Not checked by eye (offscreen has no fonts or focus ring): see the Start page item in
    R9's hand check.

- [x] **Start page redesign (2026-11-29, after Leon's review).** Leon on the R8 page: "not
  elegant at all, why is it so thin in the window and why does nothing look planned? and
  the examples look terrible, the thumbnails". What was wrong: one 880 px column centred
  in a 1740 px window; every section the same framed box; the Projects card stretched to
  the height of Recent files; recent entries as a bold name over a wrapped full path;
  800 px fields for "1 2 4"; seven full-width preset buttons; example pictures of the whole
  diagram, title included, squeezed into 240×120 on a grey slab, at 1x on any screen. Now
  (`ui/start_page.py`):
  - **The page uses the window:** a column up to `COLUMN_MAX` (1360 px) with at least
    `SPACE_5` each side, centred only past the maximum.
  - **A header row:** plate, *Evans* and the version (mono small caps, muted) on one
    baseline, and the links (*Documentation · Keyboard shortcuts · What's new in x.y.z*,
    small text links in the muted ink, the ink and underlined on hover or focus; no link
    blue) on the right of the same row; they drop under
    the title when the row is too narrow.
  - **Begin (5/12) and Continue (7/12)**, framed cards, top-aligned, each as tall as its
    content. Begin types G(s) as a fraction (numerator over a 2 px rule over
    denominator, 160 to 360 px wide) with the amber *Analyse* beside it, then the presets
    as small chips in a wrapping row (short name and formula, e.g. `1st order ·
    K/(τs+1)`; the menu's labels stay their accessible names). Continue has the project
    buttons and the recent projects and files as one-line rows: a type glyph, the name,
    the folder muted and middle-elided (home written as `~`, the folders of a list in one
    column, the full path as tooltip), hover and focus marks, Enter opens. The two lists
    sit side by side when the card is wide enough, else one above the other.
  - **Examples** is an unframed section (heading on a 2 px rule, as a card's header) of
    framed cards in 4, 3, 2 or 1 columns by width; a column is added (or taken away) so
    no card sits alone on the last row. Each picture fills its card at 2.2:1 on the
    card's surface (16:9 left the 3.5:1 to 10:1 diagrams a thin band in an empty box), then a 2 px rule, the title and the summary cut at two lines.
  - **Pictures** come from `ui/sim/export.py` `model_pixmap`: the model's blocks and wires
    only (the notes, often a title, would shrink the blocks to specks), put by
    `ui/sim/items.py` `add_diagram` into a scene with no view, fitted to what is actually
    painted (`drawn_rect`: a block's own box keeps room for its name and ports) with a
    12 px pad, a third of it at the sides for a diagram wider than the frame,
    drawn at the screen's `devicePixelRatioF`, cached per example, theme, size and ratio.
    They are drawn one per event-loop turn after the page shows, and again on a theme or
    block-style change or when a card's width changes by 8 px or more.
  - **Under 900 px of column** everything stacks; no horizontal scroll at 860×700.
  - **Three bugs found on the way.** (1) A theme change after the pictures were drawn
    raised `already deleted` from `ui/sim/canvas.py`: the throwaway canvas's lambdas on
    the theme and block-style signals outlived it. The canvas now connects a bound method
    (`_redraw_scene`), which Qt drops with the canvas, and the pictures no longer make a
    canvas at all. The same kind of closure, found by the new test once other tests had
    built and dropped widgets, is fixed in `ui/assistant/error_ask.py` (`ask_button`, now
    through `iconset.on_theme_change`), `ui/cedric.py` (both buttons), `ui/help.py` and
    `ui/search_field.py` (a bound `_theme_changed` each). (2) Switching to Start flashed small empty
    windows on the desktop for a moment: `refresh()` ran twice in a row, the first run's
    recent-row holders had a show queued by `addWidget`, and the second run's
    `setParent(None)` made them top-level windows before that show ran. Rows are now made
    with their parent, old ones are hidden and deleted (never unparented), and a refresh
    that finds the same list rebuilds nothing. (3) Tab order follows the page as it reads
    (Begin, Continue, examples, then the header links).
  - Tests (`tests/golden/test_start_ui.py`): the column takes at least 90% of a 1600 px
    window up to the maximum and is centred past it; Begin and Continue are not stretched;
    recent rows are one line, elided, path as tooltip, Enter opens; pictures at the device
    pixel ratio, 2.2:1, without notes, a wide one filling the width; a theme change after the pictures raises nothing; no
    window becomes visible when switching to Start, before and after the pictures; the
    example column rule; the tab order. Checked by eye on the real Windows platform in Day
    and Night at 1280×720, 1600×900, 1920×1080 and 860×700.

- [x] **R9 hand check, 2026-11-29: found and fixed (first pass).** Seen in the real
  window, Night theme, about 1600 x 1000; tests in `tests/golden/test_r9_hand_check.py`.
  - **A wrong axis label (a wrong reading).** Bode of T showed "omega (rad/s) (x1000)"
    over ticks that were already 10^0 to 10^3: pyqtgraph's automatic SI prefix. Fix:
    `_style_chrome` (every `apply_theme` plot: the analysis panes, the scope, the apps)
    and the console figure's right axis call `enableAutoSIPrefix(False)`.
  - **The console's figure strip, 40 px tall.** The first figure docked into a sliver
    while the empty output kept the height. Fix: `MainWindow._ensure_figure_share` gives
    the figure area 40 % of the split (at least 240 px) when a figure arrives, unless the
    user has dragged the divider (`_figure_share_dragged`).
  - **`help_fm`, a leftover of the old name,** in the banner, the prompt placeholder,
    the "not defined" hint, the shortcut sheet and the site. Fix: `help` is the command
    (`help` lists the commands, `help name` prints a page's summary and syntax; page
    `help.md`, in the System group); `help_fm` stays a hidden alias.
  - **A truncated pane combo** ("T - closed loop r-"). Fix: `_FitCombo` draws its text
    elided with an ellipsis and carries the full text as its tooltip; the dropdown
    was already complete.
  - **Duplicate presets.** "Double integrator 1/s^2" and "Satellite (double integrator)"
    built the same plant, and nothing in the history says they were meant to differ
    (ch.2's satellite is the double integrator). Kept Double integrator; removed the
    Satellite menu entry, `_preset_satellite`, its Start page chip and the unused
    `tf_utils.PRESETS["satellite"]`. Six presets now.
  - **Search relevance.** Ctrl+K "step" listed "Unstable plant", "overdamped" and
    recent files, matched through scattered letters (a recent file through its folder
    path). Fix in `ui/search.py` `_best`: a title match must be contiguous or score at
    least `MIN_PER_LETTER` (2.0) per letter, and a keyword must contain the query; typos
    such as "stpe" still find "Step response".
  - **Examples that showed nothing (found later the same day).** "PID with a saturating
    actuator" had no Scope, so Run showed no overshoot; Cruise control and Inverted
    pendulum also only had a ToWorkspace / XY graph. `tools/build_examples.py` now gives
    each a Scope (PID: both responses on one two-channel scope; pendulum: the angle) and
    the four `.evx` were rebuilt. The frozen fixtures were not touched.

- [x] **R9 hand check, second pass (2026-11-29).** Seen in the real window, Night, about
  1700 x 1000; tests in `tests/golden/test_r9_hand_check.py` and
  `tests/golden/test_scope_windows.py`. Checked and fine: the console figure's share of the
  split, the log-axis label, the examples' scopes, dock and widen, creating a project then
  quit and reopen, focus on the Start tab. Four bugs:
  - **Pane combos still hard-cut** ("Step respor", "T - closed loop r-"). Cause: both
    header combos carry icons (the pane pictogram, the warning mark), and `_FitCombo.shown_text`
    elided to the whole edit field, but the style draws the icon first and the text beside
    it, so the text was cut by the field's edge after being elided to a width it did not
    have. Fix: the icon's width and gap are taken off the room; the source combo's tooltip
    now starts with the full name.
  - **Bode marker labels on top of each other** (peak, wc, BW at the curve's top). Cause:
    `separate_labels` (from R0) only ran on a view resize and only ever stacked upward, past
    the top of the plot where there is no room, so the first layout left them where the
    markers were. Fix: it re-runs on every range change too, and tries offsets 0, +h, -h,
    +2h, ... taking the first that clears the others and stays inside the view.
  - **Scopes did not open on Run.** New Scope parameter *Open at simulation start*
    (`open_at_start`, off by default, in the Properties; a file without it loads with it
    off). `SimTab.open_start_scopes` opens or raises the marked scopes where
    `model/scopeOpensIn` says, when a run starts and when it ends. On for the Scope
    blocks of the four examples (`tools/build_examples.py`, rebuilt). README and the site's
    tour mention it.
  - **Docked scope too narrow.** The side panel kept its 320 px while the scope's minimum
    is about 475 px, so its page scrolled sideways and clipped the plot, the readout and
    the tab bar. Fix: `SidePanel.ensure_width` (never narrows, capped at 60 % of the
    splitter) is called when a scope docks, with at least `SimTab.DOCKED_SCOPE_WIDTH`
    (420 px) or the scope's own minimum. The view has no fixed width and follows the panel.

- [x] **R9 hand check, third pass (2026-11-29): findings fixed.** Tests in
  `tests/golden/test_r9_third_pass.py` and `tests/test_capture_tool.py`. Checked and fine:
  undo and redo across a preset (the dot follows), Ctrl+K and Ctrl+Shift+E on Model
  (export goes to the project's `figures/`), quick insert all three ways, scope dock and
  undock after a run, the Design panel at its narrow width, a classic tab (Stability &
  Routh) in Day and Night, Day's amber and the Compare dashes by eye, a theme change
  asking to save the model and the loop before restarting, the search field at 1280 px,
  and a side panel dragged wider keeping its width after close and reopen. Six bugs:
  - **Bode marker labels still collided between curves** (two "BW 0.998", "BW 2" on top
    of them, S's "peak" cut off at the right edge). Cause: `separate_labels` already took
    every label of the plot, but kept each at its marker's x, so a label near the right
    edge ran out of the view, and the layout key ignored the x range. Fix: it also pulls a
    label left until it is inside the view, and re-lays out on an x-range change. Test: a
    Bode pane with L, T, G and S compared for G = 1/(s+1): no two label rectangles
    intersect and all are inside the view box.
  - **"peak -0.0 dB".** Cause: `f"{-0.0004:.1f}"` keeps the sign. New `core.viewer.num`
    formats with the spec and drops the sign of anything that rounds to zero; it is used
    for every characteristic label and caption and for the hover readouts (`_num`, the
    Bode magnitude and phase readouts in `ui/plots.py`).
  - **Quick insert matched scattered letters** ("gai" listed SignalBuilder,
    CompareToZero, BitwiseOperator). Cause: it used `search.score` alone, without the
    palette's minimum score per letter. Now it calls `search._best` (title fuzzy but
    tight, the category as a keyword that must contain the query as typed).
  - **A deleted toolbar's overflow hint raised** `RuntimeError: Internal C++ object
    (QToolBar) already deleted` on window close. Cause: a `QTimer.singleShot` queued by a
    toolbar resize ran `SimTab._update_overflow_hint` after the toolbar died, the Python
    tab outliving its C++ widget. Fix: the hint returns when the toolbar or button is no
    longer valid (`shiboken6.isValid`). The other listeners on `theme.notifier()`,
    `shapes.notifier()` and the application's signals are bound methods of QObjects
    (Qt disconnects those) or already guard `RuntimeError` (`iconset.bind`); none is a
    lambda that captures a widget. Test: create and close a `MainWindow`, run the queued
    hint, emit both notifiers: nothing raises.
  - **The screenshot tool's Model scene** hid the Scope block under the docked scope and
    cut the side panel's first tab to "ERTIES". Fix: the scene fits the diagram again after
    the scope docks (`fit_all` on the narrowed canvas) and `scroll_tabs_to_start` widens
    the panel until every tab fits, then reselects the scope's tab (selecting a tab
    scrolls the bar, and the scroll offset is private). Looked at once with `--only model`
    into a temporary folder: the four tabs show whole and the Scope block is visible.
  - **The Live toolbar's overflow button was an empty box and opened nothing** (1280 px,
    side panel open: Save pushed into the overflow). Cause: the application's button style
    left Qt's extension button without its glyph, and Qt replaces any menu set on that
    button with its own, empty for a toolbar of widgets. Fix: `arrange.style_overflow_button`
    (the Model toolbar's labelled "More", now shared; `OverflowStyle` moved to
    `ui/sim/arrange.py`) and `attach_overflow_menu`, which takes the press and opens a menu
    of the hidden buttons (a split or menu button becomes a submenu). `hidden_actions` no
    longer lists a bare spacer or names a button "setting". Test: at a narrow width, a click
    on the visible button opens a menu that holds Save and Open.

- [x] **Findings from Leon's own hand check (2026-11-29), fixed.** Tests in
  `tests/golden/test_apps_ui.py`, `test_cedric_accents.py` and `test_files_tab_folders.py`.
  - **The gain slider lagged and the panes flashed.** Ticks were already coalesced (a
    50 ms timer), but each one rebuilt every pane's plot widgets and the diagram. Now the
    throttle is 33 ms (`APPLY_INTERVAL_MS`), and a tick during a drag is *live*:
    `change_loop(..., live=True)` pushes the one merged undo step and calls
    `PaneGrid.refresh(live=True)`; plot panes move their existing curves with `setData`
    (`LTIViewer.set_collection(live=True)`, falling back to a full draw when the curves
    differ), and the tab-based panes, the diagram and the status wait. Markers,
    asymptote sketches and hover readouts are not updated mid-drag; the release does the
    full recompute. The locus-target drag goes through the same `DesignPanel` queue.
  - **Cedric's questions and replies looked alike.** The question is now on a band
    (the accent `signal` over `surface`, 14 %) with a 2 px accent rule and a small "YOU"
    label; the reply stays plain ink. `assistant/panel.py` `question_style`; it restyles on
    a theme change. One panel is both the side-panel tab and the app, so one change.
  - **An empty folder in the Files tab stayed open.** The tree decides a folder has
    children before reading it, so an empty one kept the open arrow once expanded.
    `ProjectFilesPanel._on_loaded` closes a folder found empty and lays the tree out again
    (no arrow). No stylesheet rule was involved: there is none for `QTreeView::branch`.

- [x] **More findings from Leon's hand check (2026-11-29), fixed.** Tests in
  `tests/golden/test_hand_check_files.py`.
  - **A `.mlx` from the Files tab showed "Open error: 'utf-8' codec can't decode…".**
    Cause: `MainWindow.open_recent` sent every file that was not a model to the plain-text
    script editor, and a `.mlx` is a zip. Now `.mlx` and `.livem` go to the Live tab
    (`LiveEditor.open`, `console/live/mlx.py`), for the Files tab, drops and Recent files
    alike (all three call `open_recent`). Figures and documents (`.pdf .png .svg .eps .jpg`)
    go to the system's default app (`QDesktopServices.openUrl`), which beats a message
    for a file the user plainly wants to look at. Anything else Evans cannot read (a
    `.wav`, a binary `.mat`) says "Evans cannot open .wav files; use Reveal in the file
    manager" and never a codec message.
  - **Model scripts are trusted once per project.** A script that resolves to a file
    inside the open project's folder is covered by one question, "Trust the scripts in
    <project>?" (`SimTab._ask_project_trust`), asked the first time a model needs one
    (on open or before a run). A Yes is kept in the settings under
    `projects/<folder>/trustScripts` (`persist.project_scripts_trusted`), not in the
    `.evproj`, so a project that arrives from someone else asks again on that machine. A
    No holds for the session: no more prompts, the open note appears once per model, and
    a run that needs a script still stops with the reason. Scripts outside the folder
    keep the per-model prompt of before.
  - **The Model workspace has a Files tab.** `MainWindow._make_files_panel` builds the
    `ProjectFilesPanel`; the Console and the Model side panels each have one, both bound
    to the open project (the empty state without one). Models open on the canvas, scripts
    in the Console.

- [x] **R9, the parts that needed no screen (2026-11-29).** *Assumed while Leon was away
  (`assumptions.md`); he can overturn any of it.* Day's plot amber `#b8900a` (2.73:1)
  became `#a17f09` (3.46:1 on the Day plot background); every curve after the first has
  its own dash pattern (`plots.STYLES`, six patterns against five colours); Edit ▸
  Preferences ▸ Appearance ▸ Reduce motion (`appearance/reduceMotion`, off by default)
  makes the search field instant, and closes the "Reduced motion" leftover; the README and
  the site's issues page list the known limitations; the stability policy's closing line
  names the `.evproj` keys and the settings keys. Tests: `tests/test_theme.py` (contrast of
  every plot line colour and of `ink_muted`, the dash patterns),
  `tests/golden/test_search_ui.py` (reduce motion both ways).


- [x] **The classic analysis tabs onto the shared design system (2026-11-29).** Last item
  of UI-8. The six tabs (`ui/tabs/system_tab.py`, `time_tab.py`, `frequency_tab.py`,
  `stability_tab.py`, `performance_tab.py`, `design_tab.py`) already took plot colours
  from `role_colour` and had no stylesheet or hex colour of their own; what was left was
  their 19 `QGroupBox` frames, which were styled by the application stylesheet and not
  drawn as the design system's DataPlate. Each is now a `design.SectionCard` (new helper
  `design.card_with(title, layout)` returns the card and the layout to fill, so the
  forms are unchanged). Nothing else changed: same widgets, same signals, same
  computations; the Compute and Apply buttons stay plain buttons because `design.py` has
  no button primitive (decision 10: the design system is not extended here). Group titles
  keep their capitals ("Steady-State Errors...", "Step Metrics"); lowering them is a text
  change for another day. `tests/test_tabs_design_system.py` fails if any `ui/tabs/*.py`
  sets a stylesheet, writes a hex or `rgb()` colour, or uses a `QGroupBox` (no allow-list).
  Not checked by eye: see the classic tabs in R9's hand check.

- [x] **2026-11-29.** ROADMAP.md trimmed to the road to 1.0; the rest lives in ROADMAPv2.md.

- [x] **The full suite died at 99 % with an access violation (found and fixed 2026-11-29).**
  Twice in a row, `python -m pytest` stopped in `tests/test_update.py`'s
  `processEvents()` loop: "Windows fatal exception: access violation", with
  "Garbage-collecting" on top of pyqtgraph's `AxisItem.generateDrawSpecs` under
  `GraphicsView.paintEvent`. The collector ran inside the paint of a window nobody could
  reach any more and freed it mid-paint. *Cause:* the windows were plots the app had
  orphaned. `LTIViewer._clear_plots` (and the same pattern in `panes.py`,
  `console/figure_view.py`, `console/live_editor.py`, `sim/sim_tab.py`) did
  `setParent(None)` and then `deleteLater()` on a widget that was still shown. A widget
  unparented while shown becomes a window with a show still queued, so every change of
  response left the old plot (a Bode pair's `QSplitter`, the old `PlotWidget`) on screen as
  a top-level window. In the app the deferred delete removed it at once. The suite never
  runs an event loop, so the delete never ran and the stray windows piled up, still shown
  and painted on every `processEvents`. The 0.34 theme-listener fixes (bound methods
  instead of lambdas on the app-wide signals) stopped keeping widgets alive forever, so
  some of them became garbage. Whether a collection landed inside one of their paints was
  down to timing: the suite passed at v0.33.0 and crashed on the same spot every run
  after. *Repro:* switching an `LTIViewer` through Impulse, Bode and Step left
  `['PlotWidget', 'QSplitter', 'PlotWidget']` shown as top-level windows (none after the
  fix). The suite run with a `gc.collect()` forced inside the first axis paint of each test
  crashed in `test_theme.py` on such a window, an `LTI Viewer` left shown by
  `test_plot_readouts.py`. *Fix:* the widget is hidden before it is unparented
  (`hide()`, `setParent(None)`, `deleteLater()`), at every site. The Start page already
  avoided this the same way. Safety net: `tests/conftest.py`'s module-scoped
  `_hide_stray_windows` hides every window a test file left shown and runs
  `gc.collect()`, so a shown, unreachable test window can no longer be freed inside its
  own paint. Many tests show a viewer or plot and never close it. The net only hides
  windows; the app bug is fixed in the app.

- **The suite in parallel (2026-11-30).** `pytest-xdist` joined the `dev` extra and
  `python -m pytest -n 12` runs the whole suite in about 4 minutes 20 seconds, against
  22 minutes 35 seconds on one core, with the same totals (6761 passed, 10 skipped).
  Nothing needed isolating: each worker gets its own basetemp, so the INI `QSettings`
  folder made by `_scratch_persistence` is per worker, and the tests that write files
  already use `tmp_path`. The one failure was `test_startup_budget.py`, a 20 s budget on
  a cold start that took 40 s with every core busy; under xdist (`PYTEST_XDIST_WORKER`)
  it still runs the subprocess but skips the time check, and the plain run enforces it.
  Full runs: `-n 12` 4:19 (plus 3:51 with the MATLAB recording absent, 12 skips); `-n 10`
  4:40; `-n 16` 4:48. `-n` is not in `addopts`, so the plain run is unchanged. Without
  `tools/matlab_reference/evans_reference.mat` (a fresh worktree) two more tests skip.

- **Hand check, fourth pass, and 0.34.1 (2026-11-30).** Overnight, on Leon's laptop
  screen at 125 % scaling with the window at 1280×720, Day and Night. Checked fine: Ctrl+0
  and the Start page's Tab order, its pictures redrawn wider, a vanished recent project
  marked and removed, *On launch* reopening a project; the Live toolbar's More menu; the
  vertical Properties tab on a short canvas; the context bar wrapping; undo across a
  console change and across a snapshot; the run lock on a 200 000 s run of the course loop
  (a derivative filter pole at 100 rad/s makes it millions of steps; Stop answered at once);
  the amber and the six dash patterns with seven compared curves; the leftover-strings
  sweep. Fourteen findings, fixed in 0.34.1 (`tests/golden/test_r10_hand_check.py`):
  the closed loop's `Mr` drawn on the open-loop plot and reported without a resonance (a
  wrong reading); Design-view snapshots kept apart from the window's store; a Routh
  `IndexError` for a pure-gain loop (found by the parallel run); cut tables and titles, and
  the System tab's table hint that only ever grew (it measured the stretched last
  section); uppercased Greek in table headers (ωn as ΩN); label pile-ups with many curves;
  underscores and carets in notation; pole-zero maps without a margin; the Start page's
  placeholder-only G(s) fields; invisible focus on Analyse and in the side panels;
  compared step responses ending at different times; a silent skip of a missing last
  project; and a stray window at start-up (a button, a combo box and the block palette
  shown before they had a parent). The suite also hung once for good: the completion
  lists, built on a background thread, met the per-test flush of deferred deletes in a
  lock-order deadlock; `tests/conftest.py` now builds them up front.
- Closed 2026-11-30 by Leon: v1's "Visual marker for the active pane". It was decided "not now" on 2026-11-23 and nobody asked; reopen if someone asks which pane a command went to.

- **Phase 1 batch, 2026-12-04** (ROADMAPv2 items 1.1, 1.5 and 1.6; tests next to
  `tests/golden/test_confident_liars.py`, and `test_sim_library.py` for 1.2's refusal).
  - 1.1 `max(A, 'omitnan')` and `min(A, 'includenan')` compared A with the letters' codes
    (a 1×7 A answered 111 109 105 ...); the flags exist only after an empty second
    argument, so the two-argument form is now "Invalid data type. Second argument must be
    numeric or logical." (the wording is Evans's; MATLAB's own is unchecked).
    `[c, c]`, `[c; c]` and `cat(1|2, ...)` of N-D cells joined the 2-D view (an N-D
    `cell(2,2,2)` pair came out 2×8): they now add along dimension 2 or 1 and keep the
    others, so two `cell(2,0,3)` give 2×0×3. The roadmap said 2×0×6; horzcat adds
    dimension 2 only (0 + 0), so 2×0×3 is what MATLAB's rule gives and the 6 was taken as a
    slip; recheck at the school computer (1.7). `cell(2,0,3)'` and any N-D cell transpose:
    "Transpose on ND array is not defined." **Won't fix, because:** `inv` of a `zpk`
    returning a `tf` is Evans's design, not an `inv` bug: `zpk(...)` itself builds a `tf`
    (`class` says `tf`; `help/pages/zpk.md` says so, and `inv.md` now repeats it). A
    separate `zpk` model type would touch every model function; it is not planned.
  - 1.5 `repmat` (also into a third dimension), `circshift`, `sort` (cell of text), `flip`,
    `fliplr`, `flipud` of N-D cells and struct arrays now work (`_remap_cells` moves the
    positions of the elements with the numeric function; `cat(3, ...)` takes struct
    arrays too), and `flip(c, dim)` of a cell had been going through numpy. Found on the
    way: `circshift` of an N-D number array was a silent wrong answer (`circshift(x, 1, 3)`
    returned x, `circshift(x, 1, 2)` shifted the folded 2-D matrix); and `sort` of a struct
    array was a raw `TypeError` (now "Undefined function 'sort' for input arguments of
    type 'struct'.").
  - 1.6 The B905 audit: ruff flagged 131 `zip` calls (the roadmap guessed fifteen), not
    only in the solver. `strict=True` where the two sides are built to match and a
    mismatch would be a bug: `sim/` (block ports and widths, state slices, the
    Runge–Kutta tableau), `core/` (zeros against cosines, gains against free flags, padded
    polynomials) and the table columns. `strict=False` written out where the code
    truncates on purpose (the `zip(x, x[1:])` pairs, the console, figures and UI code).
    The rule is on in `pyproject.toml`.

- **Bug-hunt batch, 2026-12-04** (a hunter's report, run against HEAD 4da15df from a
  copy; every finding was reproduced twice; ROADMAPv2 item 1.10 of the same day included;
  tests next to `tests/golden/test_confident_liars.py`). Each finding was checked against
  MATLAB's documented behaviour (and the recorded R2023a corpus where it has the case)
  before it was touched.
  - **Silent wrong answers, fixed.** `x(i) = []` on a cell or struct array (it left
    `{1, [], 3}` and did nothing to structs); `tf` with cell-array numerators and
    denominators built one huge SISO model, now a MIMO one (`tf({1 2;3 4}, {...})`);
    `step`/`impulse` of a MIMO model stacked all channels in one column, now
    `N x ny x nu`, and `[y, t, x] = step(ss)` gives the states; `lsim(..., 'zoh')` ignored
    the method (now `'zoh'` and `'foh'`, a bad word is an error, `[]` is the zero state,
    columns work); `[1 2;3 4]^0.5` was NaN and `2^A` the elementwise `2.^A` (now `V*D^p/V`
    in complex arithmetic and `V*diag(s.^lambda)/V`); 64-bit integer `+ - .* .^` lost the
    low bits above 2^53 (now exact, saturating); `sprintf('%d', 'a')` printed `a` (now
    `97`, one number per char); `mat2str(single(pi))` used 15 digits (7 for single) and
    `mat2str(x, 'class')` exists; `zero`, `zpkdata`, `pzmap` and `evalfr` returned
    `-2 + 0i` for real values; `tf` with a complex coefficient took the magnitude (now an
    error: Evans models are real); `tf == tf` was 0 and `isequal` of models was refused
    (both compare data now); `G'` returned `G` (now `G(-s).'`, `G.'` swaps inputs and
    outputs; a discrete `ss'` is refused); `zpk(ss)` returned the `ss`; `allmargin`
    returned a Python dict (now a struct); `[t.c] = deal(7)` stored a tuple and
    `[s.a] = deal(0)` on a struct array failed (a field list as the only bracketed target
    is now translated as a list, `[s(2:3).a] = ...` too, and `x = []; x(2).a = 1` works);
    `c{:,1}` and `s.a` as a statement printed a Python tuple (each value is its own `ans`);
    a matrix with a fraction printed integers bare (`1.5000  2` is now `1.5000  2.0000`,
    only an exact zero stays bare); an N-D array was printed twice; `damp` printed `-0`;
    `true && []` and `[] || true` returned a value (MATLAB: error "Operands to the || and
    && operators must be convertible to logical scalar values"; `if []` is still false);
    `c(1:2) = {0}` set only the first element and `c(:) = {0}` raised a TypeError (a cell
    range now takes a one-element cell for all, or a cell of the same count; 2-D and N-D
    subscripts grow the cell: this is 1.10's first part); `cellfun` and `arrayfun` answered
    the 2-D view of an N-D input (1.10's second part); `x(2) = 65` on a char and
    `x(2) = 'a'` on a number array were raw errors.
  - **Raw errors made MATLAB's.** `step(c2d(G, Ts))` and `impulse` without a time
    (the window is laid on the sample grid from the poles mapped by `ln(z)/Ts`);
    `c2d` of a discrete model, of a number, with a bad Ts (and `'foh'` added);
    `evans.core.*Error` class paths and python-control's messages for a sample-time
    mismatch, a MIMO product, a zero denominator and MIMO `tf(ss)` (now converted entry by
    entry); `lqr` takes the cross term `N`; `A(I) = X` and `A(I,J) = X` size mismatches
    ("Unable to perform assignment because ..."); `A\b` of a singular matrix warns and
    answers NaN or Inf (and a size mismatch is "Arrays have incompatible sizes");
    `A^B` of two matrices; `sprintf('%*d')`, `%ld`, `%hd` and `%.3d`; `conv([], v)` is
    empty; `~'a'`; `tf2ss(1,[1 1])` with fewer outputs than the function has shows the
    first as `ans`; `G.Numerator`, `G.Denominator`, `G.Ts`, `G.TimeUnit`, `P.A..D` read
    as in MATLAB; `exp(G)` and `abs(G)` say "Undefined function ... of type 'tf'";
    built-in errors carry MATLAB's identifiers (`MATLAB:badsubscript`,
    `MATLAB:sizeDimensionsMustMatch`, `MATLAB:UndefinedFunction`, ...) so
    `switch e.identifier` works; `x = zeros(0,3)` shows its size and class.
  - **Won't fix, because:** `class(zpk(...))` is `tf` by Evans's design (see 1.1);
    `single(1) + int8(1)` is an error in MATLAB R2023a too (the recorded corpus has it:
    "Integers can only be combined with integers of the same class, or scalar doubles"),
    so the hunter's claim was wrong; `mat2str(int8([1 2]))` is `[1 2]` in MATLAB, the
    class name only comes with the `'class'` option.
  - **Left open, in the roadmap:** 1.10 (what needs MATLAB first), 1.11 (model property
    writes, `c2d` options, display details), 1.12 (small odd answers).
  - Also: the dead `_is_dim_arg` and two unused names in `console/lib_stats.py` are gone.

  - **Round 3, 2026-12-05 (tickets 201-217 of the second hunt and 251-259 of the roadmap
    leftovers; tests at the end of `tests/golden/test_confident_liars.py`).**
    - *Silent wrong answers, fixed:* `warning('off', id|'all')` was ignored (a state table
      now: `on`, `off`, `error`, `query`, `s = warning(...)` and `warning(s)` restore);
      `[m, i] = max(A, [], 2)` returned the index as a row; a caught error is an
      `MException` (`class`, `isa`, `.stack`, `.cause`); `[a] = f(...)` stored a tuple;
      `single` was lost by `mean`, `std`, `var`, `median`, `dot`, `norm`, `trapz`,
      `polyval`, `interp1`, `linspace`, `eye`, `rand`, `randn` (`eye(2, 'uint8')` too);
      `std` of one sample was NaN; the PID Controller block's `N` was stored as `Tf` (now
      `Tf = 1/N`, read back as `N`); `error(id, fmt)` skipped the escapes; `strcat` of
      strings stripped blanks; `sim(..., 'SaveOutput', 'off')` kept `yout` (and
      `'SaveTime'`); `sum([], 1)` and `regexp(..., 'match')` of no match had the wrong
      empty size; `num2cell` and `struct` of an N-D array kept only the 2-D view;
      `size(find(zeros(0,1)))` was `0 0`; `int64(9007199254740993)` kept the literal's
      last bit (an integer literal above 2^53 is a double); `tf(..., -1)` showed
      "Sample time: 1 seconds" (now `unspecified`); a SISO model times a MIMO one is
      expanded like a scalar.
    - *Raw errors made MATLAB's:* `find(x, n, 'last')`, `histcounts` and `histogram`
      name-value options, extra parameters for `ode45` (and `ode23`, `ode15s`, `ode23s`),
      Python and numpy warnings printed into the console output (and `evalfr` at a pole
      answers `Inf`), `feedback(G, [])`, Simulink's own parameter names in `add_block`
      and `set_param` (Step `Time`, Relay `OnSwitchValue`..., Rate Transition
      `OutPortSampleTime`, Sum `'|+-'`), a failed `add_block` left a half-built block.
    - *New:* writes to model properties (`G.Ts = 0.1`, `P.A = ...`, `G.Numerator = ...`),
      `set` and `get` for models, `c2dOptions` (prewarp through `c2d(G, Ts, opts)`).
    - **Won't fix, because:** `[1 0;0 0]\[1;1]` gives `[NaN; Inf]` as the LU
      back-substitution does; MATLAB's answer for an exactly singular system could not be
      checked, so the code was left alone. `c2d 'impulse'` was not added (the first-sample
      convention is unverified), see 1.11. The README's test count was not touched.
  - **Round 4, 2026-12-05 (tickets 351-353).** `evalfr` of a MIMO model returned "Argument
    must be a scalar" (now the `ny x nu` complex matrix; `freqresp` already gave
    `ny x nu x nw`); `ss` printed raw numpy (`A = [[1.]]`, `dt = True`), now MATLAB's
    labelled matrices (`x1..`, `u1..`, `y1..`) and the sample-time/model-kind footer, as
    `tf` does. `max(zeros(0,3))` stays 0x0, closed as unverified (needs MATLAB).

- **ROADMAPv2 6.8, the site's search, example plots and page transitions (2026-12-08).**
  - *Plots under the Commands examples:* `site/plots.py` types each command's help-page
    example (the code the page shows) at a fresh `Interpreter`, catches its figures with
    `set_figure_sink` and draws the last one with `figure_mpl.draw` to SVG, at every
    build (about 12 s; 23 of 61 commands draw one). Placeholder colours become the site's
    CSS variables and text uses its mono font, so `site.js` inlines each file as it nears
    the screen and the plot follows Day and Night. matplotlib's `*{...}` style rule is
    stripped (inlined, it would style the whole page) and ids are prefixed per command.
    The Pages build needs no Qt for this; the block drawings, which do, stay committed.
  - *Site-wide search:* the build writes `search.json` (every page, every element with an
    id and a heading: sections, commands, blocks, releases; text capped at 600
    characters, about 110 KB, fetched on first open). A Search button in the header and
    "/" open a dialog; every word must match, title matches rank first. "/" moved from
    the Commands and Blocks filter to it, as decided.
  - *Page transitions:* cross-document view transitions in CSS only; the header nav's
    current sign is named (the pinned bar's clone is not, or the two names would cancel
    the transition); off with reduced motion.
- **Site: library switches, then 6.10, 6.15 and 6.16** (2026-12-08).
  - *Library switches:* search on Pagefind (the build indexes `<main>`, sections get
    `-title` heading ids), replacing `search.json` and our matcher; docstrings through
    docutils, replacing the hand-written reST parser; examples from the help loader;
    `download.js` uses site.js's copy helper. All in the `site` extra, which CI installs.
  - *6.10 Syntax highlighting:* Pygments' MATLAB lexer at build time
    (`site/highlight.py`), on every `<pre><code class="language-matlab">`; five kinds
    get a class, coloured from the design tokens.
  - *6.15 Check the download:* a drop zone under "Check your download"; Web Crypto's
    SHA-256 is compared with every file of the latest release, so a renamed download is
    still recognised. Nothing is uploaded.
  - *6.16 Search lands on the spot:* the query is kept in `sessionStorage` for the page
    the result opens; it scrolls to the entry, flashes it, and fills the Commands or
    Blocks filter, unless the filter would hide the entry (Pagefind stems words).
- **Snapshots in `loop.json`, and the root-locus legend** (2026-12-12). Leon decided the
  snapshot question: the bar stays off by default, and a project's `loop.json` keeps its
  snapshots under `"snapshots"` (no key when there are none), since nothing else keeps
  more than one design of a loop. Taking or deleting one marks the loop unsaved; they
  load with the project, leave with it, come back from crash recovery, and an unreadable
  list is dropped with a status-bar note rather than refusing the project. Found while
  retaking the screenshots: a root locus with several branches added one empty legend row
  per branch after the first; nameless curves now get no row.
  Leon's hand check the same evening: snapshots, the amber and the dash patterns read fine;
  the title bar's search field lost its left side at 125 % on some window widths (an edge
  at a fractional device pixel is rounded out of the widget). Its geometry now snaps to
  whole device pixels (`search_field.snap_to_device`). The screenshot tool hides the block
  library in the Model scene and shows recent files under `~`.
- **Bug loop round 1: ROADMAPv2 1.3, 1.4 and 1.11** (2026-12-12).
  - *Model properties:* `InputName`, `OutputName` and `StateName` can be set (kept in
    python-control's labels; its default `u[0]` reads as empty) and survive `Ts` and
    other property sets; `Numerator` and `Denominator` of a MIMO `tf` take a cell array of
    the model's size; `set(G, ...)` with no output rebinds the variable `G` (compiled in
    `matlab.py` `_expr_stmt`, `Runtime.set_target`), other variables holding the model are
    untouched; `get(G)` returns a struct of all properties.
  - *`format long`:* `pi` shows `3.141592653589793`, `single(pi)` `3.1415927` (7
    decimals), `format long e` / `format short e` write the exponent form (documented in
    MathWorks' `format` page). Digit counts for values above 10 are a guess (same number
    of significant digits), not in the documentation.
  - *`damp`* writes `Inf` for an infinite time constant.
  - *Char matrices:* `[A; B]`, `[A, B]`, `cat`/`vertcat` of char matrices, `isequal`,
    `num2str` (returns it) and `sprintf('%s', A)` (column order); new `strvcat`.
  - *Edge probe "left" list:* vector `dim`, `'includenan'`, `mode(x,'all')`,
    `cumsum(...,'reverse')`, `nonzeros` of char, `linspace` with vector end points and
    `repmat` of a char with a row count already gave the documented answer; locked by a
    test. The rest still needs MATLAB (ROADMAPv2 1.3, 1.7).
- **Bug loop round 2: tickets 101-155 from the round-1 hunt** (2026-12-12). Tests in
  `tests/golden/test_bug_loop_2.py`.
  - *Wrong answers fixed:* arithmetic on logical arrays is double (`[true true]+[true true]`
    is `2 2`, unary and binary minus too); `==`, `~=`, `>` on a char matrix are element-wise;
    `eig` of a symmetric matrix is ascending (`eigh`); `A\b` for a non-square `A` is the
    pivoted-QR basic solution, not the minimum-norm one; `end` inside a function call inside
    an index (`x(round(end/2))`, `c{max(end-1,1)}`, also in assignments and handles; the
    translator marks the call, `Runtime.call(..., nested=True)` defers it until the index
    knows its length); `kalman` returns `[kest, L, P]` (continuous models; the estimator
    takes `y` and returns `[yhat; xhat]`); `pid(Kp,0,Kd,Tf)` filters only the derivative term;
    `stepinfo` works on the response normalised by its final value (negative gain, Undershoot
    in percent as MathWorks' page defines it, Peak is the largest `|y|`) and a discrete model
    uses its exact DC gain; `format short` writes a scalar from 1000 in e-notation and gives a
    matrix with such values a common `1.0e+03 *` factor; `format bank/rat/hex/short g/long g`
    and an error for an unknown option; one-field structs print under their name; a cell shows
    `{[1]}`, `{2×2 double}`, `{@sin}`; `cellfun`/`arrayfun` keep int and single classes;
    `plus`, `power`, ... and `permute`, `squeeze`, `mode`, `cummax`, `nonzeros`, `kron`, `gcd`
    keep int and single classes; `det`, `inv`, `eig`, `svd`, `expm`, `conv`, `filter`,
    `polyfit`, `roots`, `gamma`, `factorial` return single for single; `abs`, `diff`, `real`...
    of a logical are double (and `diff` is a real difference); `containers.Map` refuses a
    value that does not fit its `ValueType`, `m.keys`/`m.values` work without parentheses and
    `[m; n]` merges; `ss(1,1)` is an error; `ss2tf` of integer data is exact; `sprintf` knows
    `\xHH`, `\ooo` and `%#o`; `trace` of a non-square matrix and `plot` with different lengths
    are errors.
  - *Raw errors made clean:* MIMO operations that need Slycot (one message, ROADMAPv2 1.12),
    improper transfer functions, `step(G, Inf)` and uneven time vectors, models in operators
    with cells and tfs, arguments that are not models (`zero(5)`, `ctrb([])`), strings given
    to numeric design functions, a bad initial state, `zeros(1e10)` (out of memory), field
    assignment on a non-struct, `set(G,...)` with no semicolon, `'a':'e'` (a char range),
    char matrices in `abs`, `floor`, `mod`... (character codes), `ss([],[],[],5)` and `tf` of it,
    a sample time that is not a scalar, a static-gain `step(tf(2,1),2)`. The mapping is in
    `matlab_runtime.friendly` (`_capability_error`).
  - *Tickets moved off:* 106 (`bandwidth` drops by `dbdrop` dB literally, so 9.9763 is right)
    and 102 (`margin` of unit DC gain was set from a MATLAB R2023a probe).
  - *Existing behaviour changed:* `kalman` no longer is an alias of `lqe` (its help page said
    so); a `containers.Map` with `ValueType 'double'` refuses text.

- **Bug loop round 3: tickets 201-238 from the round-2 hunt** (2026-12-12). Tests in
  `tests/golden/test_bug_loop_3.py`.
  - *Wrong answers fixed:* `x(idx)` with one subscript takes the shape of the index (a
    matrix source: `x(x>5)` is a column, `x([1 2;3 4])` is 2x2; a vector source keeps its
    orientation for a vector index) and reads a matrix index down its columns (201); `x=h()`
    of a function with no outputs is "Too many output arguments" (203); a result with all-zero
    imaginary part is real (`(1+2i)*(1-2i)`, `1i^2`, `sum`, `prod`...; `complex(a,0)` stays
    complex) (204); `linspace(a,b,1)` is `b` (205); an integer with a single is the integer
    class (206, two older tests changed); `tfdata` of a MIMO model gives `ny`-by-`nu` cells
    (210); `gram` of a stable discrete model, and `'cf'`/`'of'` Cholesky factors (211, 233);
    `'InputName'`/`'OutputName'`/`'StateName'` and `'Variable','p'` in the constructors, and
    `set(G, ...)` as a statement on a variable made on an earlier line (212, 213); `feedback`
    sign must be +1 or -1 (214); a static gain prints its value and `Static gain.` (215);
    ss outranks tf in `+`, `*`, `series`, `parallel`, `feedback` (220); polynomial functions
    refuse matrices (221); Pulse Generator `PulseWidth` is a percent of the period (222);
    `s = disp(x)` returns the text, `disp` of a char matrix, `display(x)` (216, 223);
    `sim(m, 0)` runs one sample (224); error identifiers and texts for a missing field, brace
    indexing a non-cell, out-of-range subscripts and ambiguous growth (225).
  - *Display:* a 1x1 array prints as a scalar (202); empty arrays say `row vector` or
    `column vector`, and `int8([])` shows its class (209); complex values with rounding noise
    use one format (217); `struct('a',{})` shows `empty` and its fields, a 1x1 struct array
    prints as a struct (218); a matrix field shows `[2×2 double]` (219); a row with a tiny or
    huge entry is all in e-notation (226); a function handle prints `@sin` (229); the stray
    `dt = 0.1` line of a discrete model is gone (351).
  - *Raw errors made clean:* discrete `step` with off-grid times, `c2d` with text for `Ts`,
    `c2d` with `c2dOptions` after the method, a complex colon end (real part, with a warning),
    `pade(T, 0)` (the order is a positive integer), `interp1`/`polyfit` length mismatch,
    `5/[1 2]` (230-232, 234-238).
  - *Tickets moved off:* 207 (`tand(45)`), 208 (`mat2str`: the page agrees with Evans),
    227 (`isa(tf,'DynamicSystem')`): MathWorks' pages do not say it.
  - *Existing behaviour changed:* `single(1) + int8(1)` became `int8` (MathWorks "Integers":
    integer with floating point is an integer). *Reverted before 0.38.1 was published
    (2026-12-12):* MATLAB R2023a raises `MATLAB:mixedClasses` for it (reference probe 62,
    the local corpus the loop's worktree could not see), so it is an error again. `1x0` empties print `row vector`, and the
    `x(0)` message lost its "(got 0)". Left open: ROADMAPv2 1.13.

- **Bug loop round 4: tickets 301-345 from the round-3 hunt** (2026-12-12). Tests in
  `tests/golden/test_bug_loop_4.py`.
  - *Wrong answers fixed:* a variable named like a Python builtin or keyword (`str`, `list`,
    `len`, `id`, `range`, `in`, `is`...) is found on the next line, by `exist`, `who`,
    `clear`, `save`, `load`, `assignin` (301); `save`/`load` keep imaginary parts, and
    `save(f, '-struct', 's')` saves the fields (302, 303); a handle held in a variable
    shows itself instead of being called (310); `varargin` is a cell, in functions too, and
    in an anonymous function (311); `isequal(@sin, @sin)` (312); `{@(x) x+1, 5}` and
    `[@() 5]`, and `[@sin @cos]` is MATLAB's "Nonscalar arrays of function handles" (331);
    an anonymous function captures the workspace variables it names when it is made, and
    sees none made later (332); string arrays: growing pads with `<missing>`, a string
    scalar grows, `unique`/`union`/`intersect`/`setdiff`/`reshape`/`sortrows` keep the
    string class, `for` and `arrayfun` pass string scalars, `strcat`, `sprintf`, 2-D `==` and
    `strlength` (305, 313-319); struct arrays: `struct([])`, empty ones keep their fields,
    "Subscripted assignment between dissimilar structures", `x(2)=5` and `c(2)=5` are
    MATLAB's conversion errors, `s(1)=[]` leaves a 1x0 struct with its fields, `x=[];
    x(2)={5}` is a cell (321-325); `stepinfo` of a discrete model (309); `max`/`min`/`fft`/
    `median`/`cummax`/`sort`/`trapz` results and `a(1)=3` narrow to real (307, 340);
    `x={}` shows `0×0 empty cell array` (304); `{true(0,3)}`, `{1:0}`, `s.a=1:0` show
    their class and size (335); `find([])` (308); `fullfile` of a cell (328); `zero` of a
    system with none is 0x1 (330); `disp 'hello world'` (333); `format long` and `short e`
    print every entry alike (334); `diff(x, n)` past the length (339).
  - *Raw errors made clean:* `linearize` by model name (327); `load` of a text file that is
    not numbers (329); empty struct arrays, char matrices, Maps, datetimes and durations
    in a cell or field print as `{0×0 struct}`, `{2×2 char}`, `{1×1 containers.Map}`,
    `{[01-Jan-2020]}` (336, 337); `hypot(3,4i)`, `fft(@sin)`, `fieldnames(@sin)`,
    `var(1,{})`, `polyder(1,{})`, `mtimes`/`mrdivide`/`find` of cells, `fft(x,-1)`,
    `num2str(5,-1)`, `diff(A,-1)`, `round(1e308,1e308)`, `zeros(1e308,1e308)` and the
    other size overflows (MATLAB's "Requested array exceeds the maximum possible variable
    size"), `interp1([],1)`, `trapz(A,3)` (341-345).
  - *Tickets moved off:* 306 (a duplicate of ROADMAPv2 1.13), 338 (`max(5,[])`: MathWorks'
    `max` page describes `max(A,[],dim)` only and does not say the two-argument empty form
    is empty or an error).
  - *Deferred:* a real `missing` value and `strings(n)` (ROADMAPv2 3.6).
  - *README:* the test count is now about 7217 (this round added 78 tests).

- **Bug loop round 5: tickets 401-439 from the round-4 hunt** (2026-12-12). Tests in
  `tests/golden/test_bug_loop_5.py`.
  - *Regressions from round 4:* a nested anonymous function keeps what the outer one
    captured, also in `arrayfun`/`cellfun` bodies and in function files (422); the
    `catch ME` identifier stays after the `try`, whatever its name (421).
  - *Wrong answers fixed:* NaN in `if`, `&`, `|`, `~`, `&&`, `||` is MATLAB's "NaN's cannot
    be converted to logicals", and `logical({1})` is an error (423); `find(0)`,
    `strfind('abc','z')` and `regexp(..., 'once')` give a whole `[]` (409, 410); deleting
    every element leaves 1x0, `x(:)=[]` leaves 0x0 (424); `x(false)` of a scalar is a
    0x0 double, a char mask that selects nothing is `''`, a cell mask 1x0 (411); an empty
    struct array from indexing or `repmat` keeps its fields and shape (428); a global
    declared at the prompt is shared with function files (416); `clear fname` forgets a
    function file's `persistent` values, and no longer empties the workspace when `fname`
    is a function (404); `clear` brings back `s` and the other presets a variable hid
    (413); a colon range ends at its limit (`0:0.1:0.3` ends at 0.3) (408); `rng(0)` is
    MATLAB's default state, `rand` gives 0.8147 0.9058 0.1270 (420); a fixed-step solver
    steps by `FixedStep`/`MaxStep` and `tout` is `0:h:StopTime` (406);
    `find_system(m, 'Type', 'block')` leaves out the model (407); `help fname` prints a
    function file's comment block (417); a string array deleted to one element is a
    string, `disp` of a 1x1 struct array is the struct, `s.a = []` shows `a: []`, `{["a" "b"]}`
    shows `{1×2 string}` (405, 414, 426, 427); `warning` alone returns the states (436);
    names show in a model's display: `From input "u" to output "y":`, state names label A,
    B, C, D (425); `format long` keeps 15 digits under a scale factor, `format short g`
    has none (429, 430).
  - *Raw errors made clean:* `polyfit([],[],1)` (412); recursion past 500 calls is MATLAB's
    "Maximum recursion limit of 500 reached" and the traceback folds the repeats (415);
    `linearize('m')` (419); `e.throw()`/`e.rethrow()` (431); `strcmp('abc',{})` (432);
    a complex `set_param` value (437); every other library function that tripped on an
    argument now says `name: Invalid input arguments.` instead of Python's text
    (433-435, 438, 439).
  - *Tickets moved off:* 401, 402 (no MathWorks page shows the display), 403 (the `sprintf`
    and `fprintf` pages do not say what is printed with no data), 418 (the `mat2str` page
    covers numeric input only; stays in 1.10).
  - *Changed test:* `test_every_form_of_clear_in_a_script` used `s.a = 1; clear s; s.a`; `s`
    is the transfer-function variable again after `clear s`, so it uses `q`.
  - *Open:* ROADMAPv2 1.14.

- **Bug loop round 12: tickets 1201 to 1203** (2026-12-23), the short last hunt.
  Tests in `tests/golden/test_bug_loop_12.py`.
  - *Raw errors:* `linearize` of a model whose blocks name workspace variables
    reads them, after InitFcn (1201); the Model tab's Linearise and a PID's
    Tune run InitFcn first too (1203).
  - *Stale plot:* deleting a snapshot takes its compared curve off the panes,
    so a new snapshot of the same name no longer shows the old design (1202).

- **Bug loop round 11: tickets 1001 to 1006, 1101 to 1104** (2026-12-23).
  Tests in `tests/golden/test_bug_loop_11.py`.
  - *Lost or wrongly saved work fixed:* a script, live script or project loop
    restored after a crash asks before saving over a file that changed since
    (1006); Save on Analyse also asks when `loop.json` changed on disk.
  - *Raw errors and gaps:* a file that cannot be opened is said in words (1002);
    a discrete transfer function or filter takes the sample time -1 (1001);
    `add_line` takes `Ifaction` (1005); `set_param(block,'Name',...)` renames the
    block (1003).
  - *Wrong model edited:* a script that closes and builds again the model on
    screen starts from the new empty one, not the old diagram (1104).
  - *Report PDF:* a lone `$` in a text cell no longer fails the build (1101);
    accented letters in code and output keep their letter instead of `?` (1102).
  - *After round 10:* a scalar into a Saturation or Dead Zone with vector limits
    runs again; the PID limit search confirms its best gains on the full grid.
  - *Off:* 1004, fast relay switching is slow (ROADMAPv2 1.16); 1103, building a
    large model from the console while it is on the canvas is slow (1.17).

- **Bug loop round 10: tickets 901 to 916** (2026-12-23).
  Tests in `tests/golden/test_bug_loop_10.py`.
  - *Lost or wrongly saved work fixed:* `save`/`load` keeps doubles, classes, cell
    and struct-array shapes and empties, in both formats (914-916); recovery keeps
    both crashed versions of a file and writes its own copy before deleting the old
    one (901, 902); open documents follow a rename or delete in the Files tab (903);
    `save_system` and `open_system` set the file Save writes (912, 913); Save asks
    before replacing a model changed on disk (911).
  - *Wrong answers fixed:* repeated poles no longer stretch the step window (910);
    step metrics with a negative final value (907); an unstable loop has no
    steady-state figures (908); "gain for damping" no longer returns a jump (909);
    models with no continuous states act at zero crossings (906).
  - *Raw errors:* `add_line` takes `Enable` and `Trigger` (904).
  - *Off:* 905, a Subsystem from `add_block` stays empty (noted in its help page).
  - *Changed test:* `test_recovery.py` expects no rewrite on the first tick after a
    restore, the copies being on disk already.

- **Bug loop round 9: tickets 800 to 826** (2026-12-23).
  Tests in `tests/golden/test_bug_loop_9.py`.
  - *Lost or wrongly saved work fixed:* File ▸ Open and Save act on the live
    script when it is in front; Ctrl+S is no longer ambiguous there; a script
    changed on disk is reloaded or asked about before being overwritten; undo
    keeps settings, scripts and the path, and console edits of the shown model
    are undoable steps; editing inside a subsystem no longer overwrites them;
    a failed update no longer leaves the window closable without asking.
  - *Wrong answers fixed:* the Nyquist count comes from the closed-loop roots,
    with marginal verdicts; frequency grids reach the closed loop and sharp
    resonances and notches; long step responses are not cut at 1000 s, and a
    loop that never settles has no step metrics; `lqr`/`lqe` refuse an
    unweighted mode on the axis; a multi-block drag is one move.
  - *Raw errors and gaps:* `linearize` on a subsystem's ports, `db`, a column
    of poles, `hsvd` of unstable and transfer-function models, `balred` of
    non-minimal ones, a one-input Product, a char assigned into `[]`.
- **Bug loop round 8: tickets 701-734 from the round-7 hunt, and 735** (2026-12-23).
  Tests in `tests/golden/test_bug_loop_8.py`.
  - *Wrong answers and lost data fixed:* wires stay on port numbers through renames, and a
    model saved with dangling wires opens with a warning (715); `set_param` and `add_block`
    apply their pairs together or not at all (719, 720); complex Zero-Pole (728) and no
    silent loss of imaginary parts (730); `tf('z')` has an unspecified sample time (711,
    712); round-off in `isstable` and `tf(ss)` (724, 725); `ode` default `MaxStep` (716);
    indexed assignment keeps the class of the array, so tests that expected the integer's
    class were changed to what MathWorks documents (733); NaN and Inf instead of clamped
    values, with a warning (726); `linearize` of delays and vector paths (705, 706);
    `sim` time vectors (708); `routh` repeated poles (709); discrete `lqe` poles (735);
    Random Number defaults (703); sections after local functions (731); and 710, 713,
    714, 717, 718.
  - *Raw errors and gaps:* Simulink's parameter names (701, 702); Demux and Mux widths,
    Sum and Product with more inputs (704, 727); vector sample times refused plainly
    (729); `from_expression` with `exp` or `sqrt` (707); infinite axis limits (721);
    MATLAB forms in the Workspace panel (722); cp1252 scripts open (723); Analyse refuses
    MIMO (732); `c2d` of a PID stays a PID (734).

- **Bug loop round 7: tickets 601-631 from the round-6 hunt, and 632** (2026-12-23).
  Tests in `tests/golden/test_bug_loop_7.py`.
  - *Wrong answers fixed:* rebuilt models keep their sample time, and `lqi` of a discrete
    model uses MathWorks' integrator (607, 609); Analyse refuses discrete models (613); a
    Transport Delay is never stepped over (601); outer wires follow renumbered ports and
    Create Subsystem leaves root ports outside (604, 614); blocks with state and the
    sources keep every channel of a vector (620, 621); `pidtune` finds the stabilising
    sign (629); unpaired complex poles are refused (611); `isequal` of char and string
    (610); `stepDataOptions` is applied (626); `out` has one row per time (632).
  - *Raw errors and gaps:* `PIDF`/`PDF` (602); copying a block, `MakeNameUnique` (603,
    624); Simulink's names (605, 619); `solve` with `abs` (606); `c2d` prewarp forms
    (608); the loop editor reads MATLAB numbers without evaluating code (612); inherited
    sample time (615); `'auto'` settings and `StopTime` expressions (616, 617);
    `SimulationOutput` methods and `[t,x,y]=sim` (618, 625); local functions in live
    scripts (622); `@name` of a shadowed function (623); `C.Kp = ...` (627); `routh`
    with a leading zero (628); ideal PID with `ss` (630); `kalman` with `Nn` (631).

- **Bug loop round 6: tickets 501-522 from the round-5 hunt, and 651-655** (2026-12-23).
  Tests in `tests/golden/test_bug_loop_6.py`.
  - *Wrong answers fixed:* the variable-step solvers integrate a Transport Delay's signal
    correctly (511); sample hits of different rates that fall on one instant are one (512);
    a subsystem In wired to its Out passes the signal (517); `ilaplace` keeps the impulse
    terms and no longer writes `gamma()` for roots of a cubic, `solve` finds every root of a
    quintic (516, 508); `kalman` takes the last `size(Qn,1)` inputs as noise and `[u;y]` as
    inputs (504); blocks added by `add_block` start with Simulink's defaults, saved models
    and the canvas palette keep the old ones (514, 515); an unknown block choice is an error
    (513); lookup tables extrapolate linearly for new blocks (518); port numbers of new
    Inport and Outport blocks are unique (509); `readtable` reads date columns (522);
    `stepinfo` takes its options and final value (502); matched `c2d` with an integrator
    (505); `pid` with a sample time (507).
  - *Raw errors and gaps:* a variable named after a function (501); `lqe` with matrices,
    `estim`'s refusal (503); `datetime` and `duration` ranges (510); solvers given a
    function's name (519); `pidtune` on a discrete or negative-gain plant, type `I`, a
    controller as the type (521, 506, 520); `linearize('m','m/In','m/Out')` (651); the
    states from `initial` and `lsim` (652); the sample time from `tfdata` (653); `C.Kp` of
    a `pid` (654); `sys(i,j)` (655).

- **ROADMAP.md tidied (2026-12-23):** the finished items below left it. What is still open
  there is R9's release and the 1.0 tag.
- **`docs/ROADMAPv2.md`, written from scratch** (asked by Leon 2026-11-29, drafted the same
  day). The plan after 1.0, built from every item then open in ROADMAP.md: 8 phases and a
  100-row map from the old items. Leon answered its 12 questions on 2026-11-30, and
  `docs/PROGRESSRULES.md` and `tests/test_roadmap_counts.py` read both files. At the tag it
  becomes the roadmap.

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
        do the same at start-up if it is ever seen. *Since 0.35.0 the app collects garbage
        only on the GUI thread (`evans.ui.collector`), which removes that cause.*
      - **Releases blocked by Windows CI (2026-11-30; solved in 0.35.0).** 0.34.0, 0.34.1
        and 0.34.2 are tagged but unpublished. Each Windows CI run since the per-test flush of deferred deletes
        (`tests/conftest.py`) crashed in a different Qt teardown race: a running QThread
        destroyed, garbage collection on the solver thread (both fixed on main), and last an
        access violation on a non-Python thread during `tests/test_theme.py`. None reproduces
        locally (about ten full runs). Options for Leon: keep chasing on CI, flush per module
        instead of per test, or drop the flush (the suite slows again).
      - CI, 2026-11-30: the Files tab folder test held a model index while the model
        changed; it went stale (a segfault on macOS, no rows on Linux). Fixed in the test;
        if Linux CI still fails it, look at the Files tab on Linux by hand.

- [x] **R9: fifth-pass findings** (2026-11-30). **S** *Fixed in 0.35.1; the compared-curves
      end was the dash pattern ending on a gap (the time axis was already shared, tests added).*
      - The Design side panel at its 240 px minimum: the Gain page's *Set K for …* buttons
        and the root-locus plot are cut off at the right, with no sideways scrollbar.
      - The help window's title repeats itself: "Evans help · Evans Help".
      - Compared curves in an analysis pane end at different times (G at 5 s, T at 5.5 s);
        the Design view got one shared time axis in 0.34.1, the panes did not.
      - *Answered by Leon 2026-11-30:* Ctrl+Shift+E exports what is on screen. Done
        (File ▸ Export ▸ *Export what is shown…*).

- [x] **R9: Leon's first-use comments on 0.35.1** (2026-11-30). **S**
      - Start page: the first rail button had the focus at launch and showed its
        frame; the numerator field takes it now.
      - The search palette closes on a press on the title bar or outside the window.
      - The project's name in the title bar is signal yellow.
      - Model toolbar on a narrow window, before *More*: the Stop and Step boxes fit
        their text, then Undo and Redo, then Linearise, lose their words. Save As is
        always in Save's small menu.
      - The snapshot bar is off by default.
      - Help ▸ About: no course, the stack, in development since September 2026,
        links to Walter R. Evans's Wikipedia page, the home page and Ko-fi.
      - Site: much less text on the home and tour pages, the trademark footer on one
        line, the *Not in Evans* sentence gone from MATLAB scripts, the install page's
        wording.
      - The home page's overview video, remade with `/brag` (2026-11-30; the plugin is
        latent-spaces/brag).
      - Snapshots, now that there are projects (*Decided by Leon 2026-12-12:* keep them,
        the bar off by default, and save them in the project's `loop.json`, since no other
        way keeps more than one design of a loop). A snapshot taken or deleted makes the loop
        unsaved; they open and close with the project.

- [x] **What published MATLAB courses needed** (2026-12-23). **L** 21 MathWorks courses run
      script by script. Built from it, out of `ROADMAPv2.md`: 3.3 (elementary functions),
      3.4 (`categorical`), 5.4 (`imread`), 5.5 (handle graphics), most of 2.3 (Lyapunov and
      Riccati equations), and `eigs` with a function handle (3.10). Also `arguments` blocks,
      MATLAB's histogram bins, data files found on the path, and `clear v`, which emptied
      the workspace. The tests are in `tests/golden/test_course_fixes.py`; what is left is
      v2 items 3.19 and 7.5.
