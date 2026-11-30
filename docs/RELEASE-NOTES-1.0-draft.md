*Draft for Leon's review. It becomes the 1.0.0 section of CHANGELOG.md and of site/pages/patch-notes.html when 1.0 is tagged. The tag date is not set.*

## 1.0.0

Evans is a control-systems workbench in Python: a MATLAB-compatible console, a block-diagram simulator and an analysis workspace for classical and modern control, in one PySide6 application. 1.0 means you can build on it without it breaking under you. From here on, versions follow a stability policy.

What stays stable through every 1.x release:

- Model and project files. A `.evx` file written by any 1.x opens in every later 1.x, and a `.fmdl` file written by 0.9 or later opens in all of 1.x. The `.evproj` project file follows the same rule. A file from a newer format is refused with a message, never misread.
- The console. A script that gives MATLAB's answer keeps giving it. A result changes only to match MATLAB, and the changelog then lists the old and new answer. Commands in the help index stay, with their argument order. Where Evans differs from MATLAB on purpose, the help page says so.
- Settings. Settings saved by any 1.x are read by every later 1.x. One that can no longer be honoured falls back to its default and never stops Evans starting. Autosave recovery files only survive a crash of the same version.

Patch releases (1.0.x) fix bugs and add help. Minor releases (1.x.0) add commands, blocks, panes and file-format fields. Only a major release (2.0) may break a promise above, and the changelog says so a minor release earlier where it can. Not promised: the wording of error messages and warnings, how plots look, the Python-side API (`evans.*`), and anything the "Not in Evans" help page lists.

## What is in 1.0

### Analyse

The analysis workspace shows one, two or four panes, each with one of seventeen contents: step, impulse, ramp, Bode, Nyquist, Nichols, pole-zero map, root locus, step metrics, the minimum-phase split, system overview, time analysis, frequency analysis, stability and Routh, performance, design and modern control. All panes read the same live loop, so one edit moves every visible view. The context bar shows G(s) and K₂(s), with a *Plant* menu for the presets and the console's systems, and *Edit loop* for the loop editor.

- Each plot pane has a *Compare* menu that adds the loop's other systems (G, L, T, S), any snapshot, and systems passed to `ltiview`.
- The snapshot bar saves the whole architecture under a name and restores it. Its Compare ticks every stored design in every pane.
- Plots read out the point under the mouse. Margins, crossover, peak and settling are marked by default, and the right-click menu adds characteristics that fit the response on screen.
- The Design tab in the side panel has Gain, Compensator (`sisotool`) and PID (`pidtuner`) views. Every change is written into K₂ at once, and a whole drag is one undo step.

### Model

The Model workspace is a block-diagram editor with 79 block types, hierarchical and conditional subsystems, MATLAB's solvers (ode45, ode23, ode15s, fixed-step ode1 to ode5 and more), scopes that open in their own window or dock in the side panel, and `linearize()` to get a state-space model from a nonlinear diagram. You can wire blocks by dragging or by clicking two in turn, and add a block by double-clicking empty canvas and typing its name. A PID block's *Tune…* opens a tuner on the plant that block sees. Models are saved as `.evx`.

### Console

The command window has 61 MATLAB-shaped commands in ten groups (`tf`, `feedback`, `step`, `bode`, `margin`, `lqr`, `place`, `c2d`, `pidtune` and more), and `s` is the Laplace variable. The prompt and the Script tab run MATLAB as written: matrices, indexing with `end`, `if`/`for`/`while`/`switch`/`try`, local functions, cells, structs, `classdef` (with the limits below), `ode45`, signal processing, `.mat` files and a wide set of figure commands including 3-D plots. A line with `import`, `def` or `**` runs as Python. Errors name the MATLAB line. The editor has sections (`%%`, Ctrl+Enter), breakpoints and stepping (F5, F10, F11), and completion.

The Live tab holds code and text cells, takes LaTeX in text cells, opens `.mlx` files, and exports a report as `.tex`, PDF (with a TeX engine installed) or HTML. *Preview* (Ctrl+Alt+P) shows the PDF beside the script. Figures sit under the command window and can be split, undocked and saved as PNG, SVG or CSV. `exportgraphics`, `saveas` and `print` write PNG, SVG, JPEG, TIFF, PDF and EPS.

### Projects and the Start page

Evans opens on the Start page (Ctrl+0): type a transfer function and press *Analyse*, load a preset plant, start or open a project, reopen a recent file, or open an example from its picture. A project (File ▸ New ▸ Project…) is a folder of ordinary files (`models/`, `scripts/`, `figures/`, `data/`, `loop.json`) named by a small `<name>.evproj`. The console starts in the project folder, the Files tab shows it, and reopening it brings back its scripts, model and layout. Evans asks once per project whether to trust its scripts.

### Cedric

Cedric, the shrimp at the foot of the rail, is the last tab of every side panel (Ctrl+\). He answers questions about the code, the loop or the model at hand, and can propose an edit or a console command that runs only when you click Run. He asks a free model on OpenRouter and needs an `OPENROUTER_API_KEY` environment variable, which Evans never saves. Help (F1) is a separate window with a page for every console command.

### Themes and accessibility

Edit ▸ Preferences (Ctrl+,) picks Day, Night or the system setting. Reduce motion turns off the search field's animation. Comparison curves differ by line style as well as colour, and Day's plot line was darkened for contrast. Ctrl+K searches every action, pane kind, block, example and help page, Ctrl+/ shows the keyboard shortcuts, and blocks can be added from the keyboard. On Windows the menus share one strip with the window buttons; View ▸ Integrated title bar switches back. The window fits a 1280 × 720 screen.

### Platforms and installation

On Windows there is an installer (`Evans-Setup-<version>.exe`, per user, no administrator rights) and a portable zip. The installer is unsigned on purpose, so SmartScreen shows "Windows protected your PC" the first time: click More info, then Run anyway. On an Apple Silicon Mac with macOS 13 or newer there is a `.dmg`; it is not notarised, so the first launch needs System Settings ▸ Privacy & Security ▸ Open Anyway. Evans checks for updates once a day on Windows and tells you of a new release on a Mac. Linux and Intel Macs run from source (Python 3.12 or newer).

## Coming from 0.x

- Menus are File, Edit, View and Help. The Apps menu is gone: the Control System Designer and PID Tuner are the Design tab, and the LTI Viewer is the panes' Compare menus. `sisotool`, `pidtuner` and `ltiview` still open them from the console.
- The loop editor is the Analyse side panel's Loop tab (*Edit loop*). The stability lamp and margins are in the bottom bar. Theme, title bar, block boxes, autosave and update checks are in Preferences.
- Export pane as PNG is Ctrl+Shift+E (it was Ctrl+Shift+P). Ctrl+Shift+L, D and T are gone with the apps.
- New models save as `.evx`, which versions before 0.20 cannot open. Your `.fmdl` files still open, and Save As offers `.fmdl` for someone on an older Evans.
- Before 0.9 the program was called FauxMatlab. Models and settings saved under that name still open.
- Evans is under the GPL-3.0-or-later from 0.21 on; versions up to 0.20.0 stay under the MIT licence. Cedric is all rights reserved.

## Known limitations

None of these gives a silent wrong answer: a missing feature stops with an error that names it. They are fixed in 1.x releases, not before 1.0.

- `categorical` arrays are not supported.
- `'InputDelay'` and `'OutputDelay'` time delays on a model are not supported.
- Three answers differ from MATLAB within a tolerance, because MATLAB's own value is approximate (0.01 to 1.2 %): `ode45` steps, `margin` and `allmargin` (Evans gives the exact gain margin, 8, where MATLAB gives 8.0011), and `stepinfo` (its peak time is 1.1 % off). The test against MATLAB's recorded answers allows 2 % on exactly these.
- Three optimisation probes are not compared yet. The recorded MATLAB answers for `linprog`, `quadprog` and `intlinprog` were taken with a third-party solver (MOSEK) on the path, so they are not MATLAB's own. They are being re-recorded; until then Evans' answers there are not checked against MATLAB.
- MIMO `bode`, `nyquist` and `nichols` are not drawn. Their numbers work; only the grid of panels is missing.
- `classdef` has no arrays of objects, `subsref`/`subsasgn`, property validation, `dynamicprops`, `@Class` or `+pkg` folders.
- `eval` inside a function reads variables but cannot set them, and `evalin` takes `'base'` only.
- `.mat` v7.3 files from MATLAB: tables, function handles and classes in them are skipped with a warning.
- Tables and dates: no time zones, `stack`/`unstack`, `retime` or `synchronize`.
- Sparse: no function handles as `A` in the iterative solvers and `eigs`, and no `lsqr`, `ilu` or `ichol`.

The full history, from 0.9.0, is in CHANGELOG.md.
