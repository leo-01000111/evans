*Draft for Leon's review, up to date with 0.38.7 (2026-12-24). It becomes the 1.0.0 section of CHANGELOG.md and of site/pages/patch-notes.html when 1.0 is tagged. The tag date is not set.*

## 1.0.0

First release under the 1.x stability policy.

### Stability policy

- Files: `.evx` and `.evproj` files written by any 1.x release open in every later 1.x release; `.fmdl` files from 0.9 onward open throughout 1.x. A file from a newer format version is rejected with an error.
- Console: A result changes only to match MATLAB, and the changelog lists the old and new value. Commands in the help index keep their names and argument order. Deliberate differences from MATLAB are stated on the command's help page.
- Settings: Every later 1.x release reads them; a value it no longer supports reverts to its default. Recovery files are read only by the version that wrote them.
- Versions: 1.0.x: bug fixes and help pages. 1.x.0: new commands, blocks, pane kinds and file-format fields. Only 2.0 may break the rules above. Not covered: error and warning text, plot appearance, the Python API (`evans.*`), and anything on the *Not in Evans* help page.

### Contents

- Analyse: One, two or four panes over one loop, each showing one of 17 views (time and frequency responses, root locus, pole-zero map, Routh, step metrics, the classic analysis tabs, modern control). *Compare* overlays G, L, T, S, named snapshots and `ltiview` systems. The Design tab (Gain, Compensator, PID; `sisotool`, `pidtuner`) writes K₂ live, one undo step per drag.
- Model: 79 block types, hierarchical and conditional subsystems, variable- and fixed-step solvers (ode45, ode23, ode15s, ode1 to ode5 and others), docked or floating scopes, `linearize`. `add_block` and `set_param` take Simulink's parameter names and defaults. Saved as `.evx`. Evans asks before it first runs a model from someone else.
- Console: 61 control commands in ten groups, and a MATLAB interpreter: indexing, control flow, local functions, cells, structs, tables, dates, `classdef`, package folders, ODE solvers, signal processing, statistics, curve fitting, symbolic expressions, `.mat` I/O, pictures, and 2-D and 3-D figures whose lines and axes can be changed through handles. Lines with `import`, `def` or `**` run as Python. Script editor with sections, breakpoints and stepping. Live scripts open `.mlx` and export `.tex`, PDF or HTML.
- Projects: A folder (`models/`, `scripts/`, `figures/`, `data/`, `loop.json`) named by a `.evproj` file, reopened with its scripts, model and layout; scripts are trusted once per project. Its `loop.json` keeps the loop's named snapshots. The Start page (Ctrl+0) offers a transfer function, presets, recent files and examples.
- Cedric: An assistant in every side panel, answering about the code, loop or model in view through a free OpenRouter model (key from the `OPENROUTER_API_KEY` environment variable). Proposed edits and commands run only when confirmed.
- Interface: Day and Night themes, reduced motion, line style as well as colour on compared curves, Ctrl+K search over actions, views, blocks, examples and help, Ctrl+/ for shortcuts. Usable at 1280×720.

### From 0.x

- The Apps menu is gone: the Control System Designer and PID Tuner are the Design tab, the LTI Viewer is the panes' *Compare* menus. `sisotool`, `pidtuner` and `ltiview` still open them.
- The loop editor is the Analyse side panel's Loop tab; stability and margins are in the status bar; theme, title bar, autosave and update checks are in Preferences (Ctrl+,).
- On the Model canvas the wheel zooms and Ctrl+wheel scrolls; before 0.36 it was the other way round. The snapshot bar is off by default (View ▸ Snapshot bar).
- Ctrl+Shift+E exports what is shown: the pane, the model diagram or the current figure.
- New models are saved as `.evx`, which releases before 0.20 cannot open; Save As still writes `.fmdl`.
- Evans was called FauxMatlab before 0.9; models and settings from that time still open.

### Changed results since 0.35

Releases 0.37 and 0.38 fixed more than 200 wrong answers and raw errors, each with a test. A script written for an earlier release can give a different result where it relied on one of these:

- Matrices: `A^0.5` and `2^A` are matrix powers. `A\b` with a non-square `A` gives the basic solution. `eig` of a symmetric matrix is in ascending order. A matrix indexed with a mask gives a column.
- Data: `imread`, `rgb2gray` and `im2gray` give `uint8`, as the file holds. `histogram` and `histcounts` pick MATLAB's bins. `load` inside a function sets the function's variables. `"f = " + 0.1` is `f = 0.1`.
- Language: `NaN` in a condition is an error. `max(A, 'omitnan')` is an error; write `max(A, [], 'omitnan')`. `rng(0)` gives MATLAB's `rand` stream.
- Control: `kalman` returns `[kest, L, P]`. `ss` outranks `tf` in arithmetic. `set(G, ...)` without an output changes `G`. `lsim` uses the method it is given. `pid(Kp, 0, Kd, Tf)` filters only the derivative.
- Simulation: `add_block` starts blocks with Simulink's default parameters, so `Sum` adds both inputs; saved models load as before. The PID block's `N` is the filter coefficient (`Tf = 1/N`). Pulse Generator `PulseWidth` is a percentage of the period. `ode1` to `ode5` step by `FixedStep`. A MATLAB Function block that uses `persistent` is refused.

The patch notes list every change.

### Known limitations

- Symbolic functions (`syms y(t)`, `f(x) = x^2`) and `dsolve` are not supported. Planned for 2.0.
- A script that fills a grid point by point runs about 100 times slower than in MATLAB. Planned for 2.0.
- Simulink models (`.slx`) do not open.
- Not every MATLAB script runs. Of 262 script files from 21 published MathWorks courses, 114 run from start to finish. Most of the others need symbolic functions, faster loops, or a toolbox, Simulink model or file that is not there.

The other known limitations and the full release history are on the site ([issues](https://evans.leongorecki.eu/issues.html#limitations), [patch notes](https://evans.leongorecki.eu/patch-notes.html)).
