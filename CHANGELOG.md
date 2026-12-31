# Changelog

Every release of Evans, newest first. The same notes, with links, are on the
site's patch notes page. The layout follows [Keep a Changelog](https://keepachangelog.com/);
from 1.0.0 on, versions are [semantic](https://semver.org/) (see *Stability* in the README).

A release adds its section here and to `site/pages/patch-notes.html`. Work that
is on `main` but not released yet goes under Unreleased.

## 1.1.3 - 2026-12-31

Faster PWM in code blocks, and more ways to write it are read.

### Changed results (old → new)

- Pulses of a code block that reads the time and a signal together are no longer missed when their
  period is written with `sin`, `cos`, `round`, `floor`, a phase or a variable of the code.
  `sin(2*pi*50*t) > 1-d` with a duty near 0.3 integrated to 0.027 over 2 s and now gives 0.489.
  Pulses shorter than about a thirtieth of the period can still be missed when they lie inside it;
  set a small Step for them.
- `pidtune` of a sampled plant with two zeros at `s = 0` gets the sign of the gains right far more
  often.

### Changed

- Fast PWM in a code block runs about twice as fast.
- A warning says when the Step is too long for the period of a code block. The warning about a
  period that cannot be read no longer appears for code such as `floor(d)`, which does not follow
  the time.

### Fixed

- `rand` without brackets, as in `u + rand`, works in the code blocks. It stopped with an error.

## 1.1.2 - 2026-12-30

Right answers for pulses written as code, for slow models in Linearise, and for sampled loops.

### Changed results (old → new)

- Pulses written as code that depends on the time alone are no longer missed. `10*(u>5)*(u<5.1)`
  in a Fcn block fed by a Clock integrated to 0 over 20 s and now gives 1, and so do pulses and
  PWM in a MATLAB Function block. Pulses too fast to follow give a warning. When the code also
  reads a signal of the model, the run stops at the times written in it and at each period of a
  `mod` it can read, and warns about one it cannot; set a small Step for others.
- *Linearise* runs a slow model for longer, until it settles: a tank with a pole at -0.00017 gave
  -0.0011. It says so when a model does not settle in time, takes a Transport Delay or a Quantizer
  as a gain of 1 (the result was 0), and with two blocks selected keeps the order they were
  selected in.
- `pidtune(G, 'PIDF')` and `'PDF'` of a sampled plant give a stable filter. The loop was often
  unstable, with a warning. A `Tf` of half the sample time or less is an error. For a sampled
  plant with an integrator, rounding could turn the sign of the gains; it no longer does.
- `errconst` of a sampled or state-space loop comes from the model itself. A loop with two
  integrators sampled at 1 ms was type 0 with `Kp` near -1124, and is type 2.
- `dcgain` of a transfer function with an integrator has the right sign when the other factors of
  the denominator are negative: `dcgain(tf(-1,[1 -1 0]))` is `Inf`, not `-Inf`.
- `lsim` of a sampled model stops with an error when the step of `t` is not its sample time. It
  filled in the input between the samples.

### Changed

- `c2d` warns when a transfer function in z has too few digits for the model at this sample time,
  and suggests `c2d(ss(G), Ts)`.

## 1.1.1 - 2026-12-30

Right answers for a PID with a state-space plant, for responses that start late and for loops
sampled fast, and a window that fits a laptop screen.

### Changed results (old → new)

- An ideal PD or PID times a state-space plant keeps its integral and its exact zeros. `margin`,
  `dcgain`, `errconst` and `stepinfo` of such a loop could be wrong without a warning:
  `dcgain(feedback(pid(20,10,5)*ss([0 1;-2 -3],[0;1],[1 0],0),1))` gave 0 and now gives 1.
- Bode plots no longer mark a bandwidth or a peak where there is none, as on a plant with an
  integrator. The marks now agree with `bandwidth` and `getPeakGain`.
- `step`, `impulse` and `initial` with times that do not start at 0 return the response at those
  times. `step(tf(1,[1 1]), 2:0.5:4)` gave the values from 0 to 2 and now starts at 0.865. A sampled
  model can also be asked for some of its samples only, as in `impulse(Gd, 0:2*Ts:8)`.
- `margin` and `allmargin` of a sampled state-space loop are right at fast rates. Four lags sampled
  at 0.2 ms gave infinite margins; the gain margin is 1.31 and the phase margin 14.7°.
- `dcgain` of a state-space model with an integrator is `Inf`. It was often a number near 1e16,
  with either sign.
- A loop exactly on the edge of stability is called marginally stable in the Frequency tab, as in
  the status bar. Rounding used to decide between stable and unstable. `stepinfo` and the step
  metrics give no settling time for such a loop.

### Changed

- A decimal comma typed in a block's field, such as `0,5`, is refused with a hint. It was read as
  the two values 0 and 5. Lists such as `2, 5` and `[0,5]` still work, and saved models load as
  before.
- The PID page of the Design panel says which controller is in the loop, and marks other gains as a
  proposal. *Use these gains* puts them in the loop.
- In a narrow pane, Compare and Plot share one *More* button.

### Fixed

- With two or four panes, opening the side panel made the window wider than a laptop screen.
- `bandwidth` of a state-space model took several seconds.

### Security

- PDF Preview and PDF export no longer look for a TeX program in the folder of the open script.
  Another person's folder could hold a program with that name, and Preview ran it without asking.

## 1.1.0 - 2026-12-27

More commands of a first control course, and transfer functions with several inputs and outputs.

### Added

- `residue` for partial fractions, with repeated and complex poles, and the way back.
- `connect` and `sumblk` build a block diagram from the names of its signals. `append` puts models
  beside each other, and `G.u` and `G.y` are short for `G.InputName` and `G.OutputName`.
- `sigma` plots the singular values of a frequency response, and `bodemag` the gain alone.
- `rlocfind(G, p)` gives the gain that brings a closed-loop pole to a point `p` of the root locus.
  `reg` builds the regulator of a state feedback and an estimator.
- `gensig`, `lsiminfo`, `ord2`, `filt`, `d2d`, `tzero`, `augstate`, `piddata`, `db2pow`, `pow2db`
  and `splitlines`.
- `[G H]` and `[G; H]` join models into one with several inputs or outputs.
- Transfer functions with several inputs and outputs work in `ss`, `feedback`, `zero`, `inv`,
  `minreal`, `norm`, `c2d`, `d2c` and `lsim`. They stopped with an error.
- `bode`, `nyquist` and `nichols` of a model with several inputs or outputs draw one panel for each
  pair.
- `linearSystemAnalyzer`, `controlSystemDesigner` and `pidTuner` open the same apps as `ltiview`,
  `sisotool` and `pidtuner`.

### Changed results (old → new)

- `[s, i] = sort(d, 'descend')` of dates and durations keeps equal ones in their order, as it does
  for numbers since 1.0.9.
- `G.InputName = {'a', 'a'}` stops with an error, and so do `OutputName` and `StateName`. Evans
  kept one name and dropped the other.

## 1.0.9 - 2026-12-27

Help pages for commands that had none, matrix commands on symbolic arrays, and right norms for
sampled models in state space.

### Changed results (old → new)

- `norm`, `hsvd` and `balred` of `ss(M)`, with `M` a discrete transfer function
  whose poles crowd near 1: with 0.1 ms samples, `norm(ss(M))` of `12/((s+1)(s+2)(s+3))` gave
  0.00076, not 0.011.
- `norm(G, Inf)` and `getPeakGain` of a model with several inputs and fewer outputs, or the other
  way round: with 3 inputs and 1 output the answer could be more than twice too large, and most
  such models stopped with an error.
- `G.z` of a transfer function is its zeros. It gave the transfer function `z`.
- `a.T` of a matrix, `s.upper` of a text and similar stop with an error, as in MATLAB. They
  read values from Evans' own code: `a.T` came back as `a`.
- `rat` of several numbers gives a row of text for each, and `rat(0.5)` is `1 + 1/(-2)`, not
  `0 + 1/(2)`.
- `diag`, `fliplr`, `flipud`, `rot90`, `flip`, `permute`, `mean`, `trapz`, `polyval`, `max`,
  `min` and `sort` of symbolic arrays. They gave back their input, or a zero: `diag([a b; b 2])`
  was the whole matrix. `median`, `range`, `cumtrapz`, `bounds`, `compan`, `meshgrid` and
  `sortrows` of symbols were wrong in the same way and now stop with an error.
- `factor(sym(12))` is `[2 2 3]`, not `12`.
- `istriu`, `isdiag`, `issymmetric`, `find` and `any` look at every entry of a symbolic
  array. `find(sym([0 1]))` came back empty. `log(sym(0))` is `-Inf`, not `Inf`.
- `[s, i] = sort(x, 'descend')` keeps equal values in their order: `i` of `[1 2 2]` is `[2 3 1]`,
  not `[3 2 1]`.
- `issymmetric(A, 'skew')` and `ishermitian(A, 'skew')` test for a skew matrix. The word was
  ignored.

### Changed

- `fsolve`, `fzero`, `fmincon`, `linprog` and the other solvers say how they ended in one or two
  short sentences of Evans' own. Some errors and warnings are worded anew too, such as those of
  `reshape`, `readtable`, `quadgk` and `nchoosek`.

### Added

- 124 help pages. Commands that belong together share a page, so `help plus` and `help normpdf`
  find one too.
- `eig(A, B)`, for example `eig(K, M)` for the natural frequencies of a structure, and the
  options `'vector'` and `'matrix'` of `eig`.
- `reshape`, `triu`, `tril`, `cumsum`, `cumprod`, `kron`, `repmat`, `circshift`, `blkdiag` and
  `toeplitz` of symbolic arrays.
- `[f, e] = log2(x)` and `[n, edges, bin] = histcounts(...)`.
- `G.Z`, `G.P` and `G.K` of a transfer function can be read and set.
- More of the commands Evans does not have say so when you type them, `residue` and `bodemag`
  among them.

### Fixed

- `f = figure; close(f)` works before anything is plotted, and `isgraphics(gcf)` is true.
- The closed-loop poles of `lqr` print without `+ 0.0000i` when they are real.

## 1.0.8 - 2026-12-27

Wrong answers in state-space commands, symbolic integrals with steps, and models that run for
nanoseconds or for days.

### Changed results (old → new)

- `norm(G, Inf)` and `getPeakGain` of very fast plants: at 1e7 rad/s the answer could be a few
  hundred times too small. `hsvd` and `balred` are right there too.
- `c2d` of a transfer function with a very large or very small gain keeps its digits: with
  0.1 s samples, `1e-14/(s^2 + 3s + 2)` came out with a DC gain 29 % too large.
- `norm`, `getPeakGain`, `hsvd` and `balred` of a discrete transfer function whose poles crowd
  near 1: with 1 ms samples, `norm(M, Inf)` of `12/((s+1)(s+2)(s+3))` gave 0.19, not 2.
- `norm(M, Inf)` and `getPeakGain` take a discrete model with a pole at 0 (stopped with an error).
- `step` and `impulse` of a discrete model draw up to 100,000 samples (stopped at 20,000, before
  such a model had settled).
- `zero` of a state-space model no longer lists a zero near infinity (about 1e15) that the
  model does not have.
- `place`, `acker` and `estim` work on very fast plants. A third-order transfer function at
  1e7 rad/s, turned into state space, stopped them with "not controllable" or "not observable".
- `canon` of a third-order transfer function turned into state space works at 1e4 rad/s and
  up (stopped with an error). So do `balreal` at 1e7 rad/s, and `minreal` (missed a
  cancellation) and `d2c` (a few percent off) at 1e-7 rad/s.
- `lqr` no longer refuses `Q = C'*C` of some such fast models (it said that `Q` is not
  positive semi-definite), and `lyap` keeps its digits at 1e-7 rad/s (could be far off).
- `canon(G, 'modal')` says that there is no modal form when a repeated pole lacks an
  eigenvector; for some, such as poles at -10, -10 and -20, it gave a wrong model.
- `estim(sys, L)` takes any column as the gain, as in MATLAB. One whose numbers were all
  negative was read as pole locations, with a warning. Poles go in a row.
- `int` of a symbolic step over a range counts both sides of the step:
  `int(x*heaviside(x-2),x,-3,4)` gave 3.5, not 6.
- `diff(abs(x))` is `sign(x)` and `int(abs(x),x)` has a closed form. Both came out in terms
  of `real(x)` and `imag(x)`, or not at all.
- Models that live for micro- or nanoseconds run as slower ones do: the Rate Limiter and
  Backlash blocks lagged 1 ms behind however short the run, and samples less than 1 ns apart
  were taken for one.
- A Rate Limiter or Backlash block in a run of hours or days no longer holds the solver to
  steps of a few milliseconds.
- `union`, `intersect`, `setdiff` and `setxor` take `'rows'`.
- `setxor` gives its indices, keeps the order with `'stable'`, and answers two matrices with
  a column (was a row).
- `deblank` of a table of characters keeps its rows equally long, and `string` takes one.
- `structfun` without an output shows its answer (printed nothing), and `rgb2gray` takes a
  colour map.

## 1.0.7 - 2026-12-27

Very fast, very slow and very small models get the same answers as ordinary ones in many more
places, and text with several rows works as a table of characters.

### Changed results (old → new)

- `randi` and `randperm(n)` give MATLAB's numbers for a seed, as `rand` does: after
  `rng(0)`, `randi(10, 1, 5)` is `9 10 2 10 7` (repeated, but with other numbers).
- A piece of a cell or struct array has the shape of its index: `c([1 2; 3 4])` is 2-by-2
  (was a row).
- Text with more than one row, `a = ['abc'; 'def']`, can be written into: `a(1, 2) = 'X'`,
  `a(3, :) = 'ghi'`, `a(1, :) = []` and `a(:) = 'q'` gave something else without an error.
  `a = 'abc'; a(2, :) = 'def'` makes the second row (made one long row).
- `'abc''` and `a(:)` of text are columns, and `a'` turns a table of text (all three gave
  the text back as it was). `isspace`, `isletter`, `isstrprop`, `num2cell`, `strcat`,
  `rot90` and `unique(a, 'rows')` read such a table character by character.
- `mat2str(zeros(2, 0))` is `zeros(2,0)` (was `[;]`).
- `round` keeps odd whole numbers past 2^52 (they moved by one), and
  `round(0.49999999999999994)` is 0 (was 1).
- The Routh table's stability range keeps its upper limit for loops of fifth order and up:
  `1/((s+1)(s+2)(s+3)(s+4)(s+5))` is stable for `-120 < K < 466.163` (said `K > -120`, so
  unstable gains read as stable). A loop stable in two ranges names both.
- The Routh table and the limiting gain are right for very small and very large
  coefficients, as in a fast circuit (the table took coefficients under 1e-12 for zeros and
  counted unstable poles that are not there).
- Very fast, very slow and very small models get the answers of ordinary ones. A slow pole
  (1e-7 rad/s) is no longer taken for an integrator in the system type and the steady-state
  errors; the automatic Bode range reaches the corners of a megahertz circuit (it stopped at
  1e6 rad/s); overshoot, rise and settling time exist for final values under 1e-12 (were
  NaN); and PID tuning finds its crossover above 1000 rad/s.
- `ss`, `step` and the Transfer Fcn block keep every numerator coefficient: a leading one
  under 1e-14 was dropped, so `ss(tf([4e-15 5e-15], [1 3 2]))` had lost its zero.
- Tuning a PID block in a model sees a fast plant whole: `1e10/(s^2 + 2e5 s + 1e10)` was
  read without its `s^2`.
- A PID block without a derivative no longer carries the derivative's filter. Its 0.01 s set
  the solver's step, so a loop round a process that takes hours or days hardly advanced. The
  linearised model has one pole fewer too.
- A run whose signals are as small as the solver's absolute tolerance (AbsTol, 1e-9) says so
  and names the setting; it gave a wrong curve without a word.
- An unstable pole hidden by a cancellation is reported in very slow models as well, and the
  Ziegler-Nichols step method works on plants whose gain is under 1e-12.
- Slow factors are written in full: `s² + 2e-4 s + 1e-8` was shown without its last term, and
  a polynomial without the coefficients under 1e-12.
- A PID keeps gains under 1e-12, as a plant with a very large gain needs them.
- The ultimate gain of a loop sampled very fast is found, and tuning a sampled plant looks
  for its integrator at z = 1 (it looked at z = 0).
- Canonical forms, `ss2tf` and the controllability and observability verdicts of the
  state-space analysis are right in far more units of time and signal (`rank(ctrb(A, B))`
  still depends on them): at 1e7 rad/s a plain third-order plant was called uncontrollable,
  and an output scaled by 1e-13 lost the digits of its transfer function.
- PID tuning of a sampled plant works at any sample time. Below about 1 µs it chose a crossover
  far under the plant's speed, and gains to match.
- The root locus names the gain at which a real pole crosses the axis: `rlocus(tf(1, [1 -1]))`
  crosses at K = 1 (the plot named no crossing, and the Analyse tab said there was none).
- A Zero-Pole block reads `-1+2i -1-2i` as two poles (added them up to `-2`).
- The Quantizer block rounds a value exactly half way away from zero, as `round` does
  (rounded it to the even step).

### Fixed

- `randi` makes arrays of the integer classes, `single` and `logical` (true where the number
  is above 0).
- `reshape`, `permute`, `circshift`, `sortrows` and `mat2str` take text with several rows.
- A list typed into a block's field needs no brackets when it holds names, sums or complex
  numbers: `-1+2i, -1-2i` and `a, 2*a` work, as `1, 2` did.
- The Discrete PID's description named the wrong integration method; it is forward Euler.

## 1.0.6 - 2026-12-27

Large 64-bit integers are exact, arrays with three dimensions work page by page, and
building a large open model from the console is quick.

### Changed results (old → new)

- 64-bit integers past 2^53 are exact in `+`, `-`, `*`, `/`, `mod`, `rem`, `idivide`,
  `cumsum`, `diff`, `gcd`, `isequal`, `unique`, `num2str` and comparisons (the last digits
  were rounded to a double's). `int64(9007199254740993)` keeps its literal.
- `fft`, `var`, `mode`, `trapz`, `filter`, `prctile`, the `mov` functions and about 25 more
  work on each page of a 3-D array, and along its third dimension (read the pages side by
  side, as one wide matrix). `cov`, `corrcoef`, `triu`, `tril` and `kron` say they need a
  matrix.
- `sum`, `prod`, `any`, `max` and `mean` of an empty 3-D array keep its other sizes
  (`sum(zeros(0, 3, 2))` is 1-by-3-by-2), and `zeros(0, 1)'` is 1-by-0.
- `interp2` and `griddedInterpolant` with `'nearest'` take the next point when the query is
  half-way, as `interp1` does (took the one before).
- `etime(t2, t1)` is `t2 - t1`, so `etime(clock, t0)` is positive (had the sign turned).
- `textscan` gives `int32` for `%d` and `uint32` for `%u` (gave doubles), and reads `%d8` to
  `%u64` and `%f32`.
- `tfdata` pads the denominator of an improper model to the numerator's length.
- `datestr` writes ` 6:00 PM` for `'HH:MM PM'` (was `06:00 PM`); `fullfile` uses `\` alone on
  Windows; `isobject` of a `containers.Map` is true.
- `series` and `parallel` with index vectors stop with an error (took the indices for gains).

### Fixed

- `+`, `-` and `.*` on large arrays of 64-bit integers are several times faster when the
  values are below 2^53. Larger values are worked out exactly, which takes longer than
  before, above all for `/`.
- `validateattributes` accepts the integer classes and `single`.
- Several help pages said Evans could not do things it can.
- `add_block` and the other model commands no longer slow down a large open model: it is
  drawn once for each command or script, which is one step for Undo (in our test,
  100 blocks in one script took 9 s, now 0.2 s).

## 1.0.5 - 2026-12-27

Models with several inputs and outputs answer channel by channel, and every help page is
on the website.

### Changed results (old → new)

- `step` and `impulse` of a model with several inputs or outputs draw one panel for each
  pair (was one crooked curve).
- `stepinfo` of such a model gives one struct for each pair, and `zpkdata` one cell (were
  numbers for no pair in particular). `bandwidth`, `errconst` and `ramp` now ask you to pick
  one.
- `estim(sys, L)` with a gain `L` gives the estimator, as in MATLAB (took the gain for
  poles). A column of stable poles is still read as poles, with a warning.
- `zero` gives a column, as `pole` does (was a row).
- `sprintf('x = %d\n', [])` keeps the text after the empty value (stopped before it).
- `num2str` of a matrix with a format gives one line for each row (was one long line).
- `max` and `min` of a 0-by-3 matrix are 0-by-3, and `roots([0 0])` is 0-by-0.

### Fixed

- Two sampled models can be drawn by one `step` or `impulse` (was an error).
- `step` and `impulse` of a matrix of transfer functions work (was an error).
- `title` after `bode`, and the margins that `margin` writes there, show on screen.
- `strtrim` takes a character matrix.
- The legend of a saved figure can be read on a dark background.

### Website

- Every help page is on the site under Commands, with its examples.

## 1.0.4 - 2026-12-27

Greek letters and subscripts in plot labels, control charts with their own grids, 75 more
help pages, and a diagram you can work on from the keyboard.

### Changed results (old → new)

- Whole numbers past 2^53 are ordinary doubles: a factorial in a loop reaches `Inf` past
  170! (was an error).
- `cellstr` of a categorical or datetime array keeps its shape, and gives a cell for a
  single value (was a column, and text).
- `rlocus` of a sampled system gives the gain at which it leaves the unit circle (was the
  imaginary axis).
- `title('x_1')` and other labels are read as TeX, as in MATLAB. Pass
  `'Interpreter', 'none'` to show them as typed.

### Plots

- `\alpha`, `x_1`, `m/s^2`, `\bf` and `\it` work in titles, labels, legends, texts and tick
  labels, on screen and in saved figures. `'Interpreter'` takes `'tex'`, `'latex'` and
  `'none'`.
- `ngrid`, `sgrid`, `zgrid` and `grid on` draw the grid of a Nichols, Nyquist, root locus or
  pole-zero plot on screen; they only reached some of the saved figures.
- A root locus marks the open-loop poles and zeros and is smooth where branches meet.
- A Nyquist diagram of a loop with an integrator shows the part around -1, in the console
  and on Analyse.
- `legend` goes where `'Location'` asks (on screen, the `outside` places stay just inside the
  axes), and `[az, el] = view` reads the angle you turned a
  3-D plot to.
- Long curves are thinned to the screen while they are drawn, so they move faster.

### Model

- Tab picks a block, the arrows move it and Enter opens it.
- Block search knows Simulink's names, and blocks added one after the other stand side by
  side.
- An empty or damaged model file is described in words.

### Console

- `routh`, `jury`, `zn` and `errconst` print as a table or a structure.
- Loops over plain numbers are faster.
- A wrong closing bracket is an error at once, and scripts saved as UTF-16 open.

### Cedric

- He is told which commands Evans has for your question and how to change what is on screen.

### Help

- 75 pages for commands that had none, from `sin` to `odeset`.
- Five guides: enter a plant, read the margins, tune a PID, build a diagram, and get a
  figure into a report.
- Plots, the console and the diagram have names a screen reader can read out.

### Analysis

- When stability or a prefilter gain cannot be computed, Evans says so instead of guessing.

## 1.0.3 - 2026-12-27

Cedric connects with one button, an error in a model points at the right block, and a
seeded `rand` fills a matrix in MATLAB's order.

### Changed results (old → new)

- After `rng(0)`, `rand(2)` is `[0.8147 0.1270; 0.9058 0.9134]` (was
  `[0.8147 0.9058; 0.1270 0.9134]`): matrices are filled column by column. Vectors are
  unchanged.
- `dec2bin`, `dec2hex` and `dec2base` of several numbers give a char matrix (was an
  error), and `bin2dec` and its relatives read one.
- `isa(G, 'lti')` is true for a model (was false).

### Cedric

- *Connect OpenRouter* opens OpenRouter in the browser and brings the key back, with no
  terminal. The key is kept in Windows Credential Manager or the Mac keychain, and
  *Disconnect* removes it. `OPENROUTER_API_KEY` still works and comes first.
- With *Reduce motion* on he keeps still.

### Model

- An error marks only the block it is about. A block called `a` was marked for any
  message with an a in it.
- Inputs of different sizes are found before the run, with the block and the sizes:
  "Sum 's': the inputs have different sizes: in1 has 3 values, in2 has 2 values."
- The PID saturation example is laid out so that no wire runs behind a block.

### Console

- `cellfun`, `arrayfun` and `structfun` take shortened option names, as in `'uni', 0`.
- `colon(1, 3)` works (always failed).
- Deleting an element that is not there, `lead` and `lag` with the wrong `alpha`, and
  `place` without its matrices say what is wrong and what to write.
- `exp(-0.5*s)` points to `pade`.

### Help

- The *lead* and *lag* pages design a compensator step by step.
- Several pages no longer say that Evans lacks something it has, such as `rng` or `expm`.
- Headings in two panels and in the analysis report are shorter.

### Updates

- An update without a published checksum is refused (the check was skipped).

## 1.0.2 - 2026-12-26

Clearer plots and controls, help when something goes wrong, a safer Cedric, and wrong
answers that a comparison with GNU Octave and a review of the project found.

### Changed results (old → new)

- `lsim` without a method holds an input that jumps: `lsim(tf(1,[1 1]),[0 0 1 1 1],0:4)`
  is 0, 0, 0, 0.632, 0.865 (was 0, 0, 0.368, 0.767, 0.914). Give `'foh'` for the old
  answer. Smooth inputs are unchanged.
- Simulator: very fast transfer functions are as accurate as slow ones. A 1 ns lag run
  for 5 ns is right to 2e-7 (was wrong by up to 0.34).
- `diff` of a row of dates or durations is a row (was a column).
- `strcmp` and `strcmpi` of two equal char matrices are true (were false).
- The poles from `lqr`, `lqi` and `lqe`, and the values from `hsvd`, are columns (were
  rows).
- `str2double('1 2')` is `NaN` (was 12), and `sprintf('%s',3.5)` is `3.500000e+00` (was
  `3.5`).
- The `Count` of a `containers.Map` is a `uint64` (was a double).
- The DC motor example settles without overshoot.

### Security

- A link in a live script or in one of Cedric's answers opens only when it is a web or
  mail address. One to a file or a program did open. Pictures in his answers are not
  loaded.

### Analyse

- The loop is still there the next time Evans opens, with no project needed. After a crash
  Evans offers it back.
- An unstable closed loop is announced in the loop bar and in the step metrics, and its
  poles are marked in red on the root locus.
- Bode magnitude and phase share one frequency axis and are taller. The grid is drawn
  under curves, markers and legends.
- Each plot pane can copy or save its figure on a white page (PNG, SVG, PDF). Export has
  *Active pane as figure…* and *All panes as PNG…*.
- Design shows the controls and the numbers first and the plot below. The gain panel has
  one labelled row for each target.
- Numerators and denominators can be typed as polynomials, such as `s(s+1)(s+5)`.
- *Edit loop* says whether the block and the closed loop are stable, marginally stable or
  unstable.
- A first launch in a low window opens two panes.

### Model

- The first Run shows a plot, and a run with no scope open offers its signals.
- A touchpad no longer makes the canvas zoom wildly, and a pinch zooms.
- Saving a model includes values typed but not applied.

### Cedric

- The card of a command shows what Evans answered, or its error, and says when the console
  was busy. *Ask about this* sends the answer with your next question.
- He is told never to work out numbers himself, but to propose the command that does.
- He uses a model that is still offered, and says when an answer was cut off.
- The setup card says what is sent.

### Help and files

- *Help > Report a problem* shows a report to edit and copy. More errors reach the log.
- Search understands everyday words and looks inside help pages.
- The installers of past updates are deleted (124 MB each), also by the uninstaller.
- Qt Virtual Keyboard is no longer shipped.
- Cedric may be passed on inside unchanged copies of Evans. *About* links to the privacy
  page.

## 1.0.1 - 2026-12-26

Wrong answers, three ways a model could run code unasked, and lost work, most of them
found by a review of the whole project.

### Security

- A model that is not trusted can no longer run a `.m` file that lies beside it: its
  block values are read with built-in names only.
- Trust is in a file's content, not its place. Evans asks again when a trusted model or
  live script was changed outside Evans.

### Fixed: lost work

- A `save` to a `.mat` file that fails part way, on a full disk for example, keeps the
  old file.
- A model file that cannot be drawn no longer replaces the open model, where Save wrote
  it over the open model's file.

### Fixed: number boxes

- On a system with a decimal comma, `0.5` typed in a number box became 5. Now `0.5` and
  `0,5` are both a half everywhere.
- `1 0,5` typed as coefficients was read as 1, 0 and 5. It now asks for a point. Lists
  such as `1,2,4` still work.

### Changed results (old → new)

- `margin` and `allmargin` find crossings at the Nyquist frequency and on ordinary
  sampled plants: the gain margin of `tf(1,[1 -0.5],0.1)` is 1.5 (was `Inf`), the phase
  margin of `1e6/(s(s+100)(s+1000))` sampled at 1 ms is 83.5° (was `Inf`).
- The delay margin is the least over every crossover: 0.188 s for
  `1000/(s⁴+2.4s³+100.8s²+200s)` (was 0.648 s).
- The modulus margin looks at both ends of the curve: 1 for `10/(s+1)` (was `NaN`).
- `dcgain` of a stable plant at a fast sample rate is finite: 1.000 for a four-pole plant
  at 1 ms (was `Inf`).
- `minreal` and `balred` keep small and widely spread dynamics: `minreal(tf(1e-10,[1 1]))`
  keeps its plant (was 0). The default tolerance is MATLAB's `sqrt(eps)`.
- `step` and `stepinfo` follow a fast transient beside a slow pole: the overshoot of
  `tf(1e5*[1 0.05],[1 100 1e5 5e3])` is 60.5 % (was 1.6 %). The Design tab's plot too.
- `zn` stops with an error when its gains would make the loop unstable (was those gains).
- Root locus asymptotes are right for a negative loop gain.
- `damp` lists the poles by ascending frequency, as MATLAB does.
- `zero` works on state-space models that are not square, and `d2c` on models with an
  integrator (both were errors).
- Simulator: no edge of a Pulse, a repeating sequence or a PWM signal is stepped over.
- Simulator: PID blocks with limits work with negative gains (they locked at a limit).
- `linearize` uses the settled value of discrete blocks (was their starting value).
- MATLAB code in a block uses MATLAB's functions: `zeros(3)` is 3×3 (was three values).
- The PID tuner looks only at its own loop, and no longer calls a stable one unstable.

### Fixed: the window

- Return after `hold on` or `grid on` runs the line as typed (it wrote `hold ones()`).
- Return applies the values typed for a block, and Run and Linearise use the values shown.
- The search field no longer covers Run where Evans does not draw its own title bar, as on
  macOS.
- Your question to Cedric can be read in both themes.
- A plot command in a MATLAB Function block stops with a clear error.
- Five statements of control theory in the help pages are corrected.

## 1.0.0 - 2026-12-25

First release under the 1.x stability policy.

### Stability policy

- Files: `.evx` and `.evproj` files written by any 1.x release open in every later 1.x
  release; `.fmdl` files from 0.9 onward open throughout 1.x. A file from a newer format
  version is rejected with an error.
- Console: A result changes only to match MATLAB, and the changelog lists the old and
  new value. Commands in the help index keep their names and argument order. Deliberate
  differences from MATLAB are stated on the command's help page.
- Settings: Every later 1.x release reads them; a value it no longer supports reverts to
  its default. Recovery files are read only by the version that wrote them.
- Versions: 1.0.x: bug fixes and help pages. 1.x.0: new commands, blocks, pane kinds and
  file-format fields. Only 2.0 may break the rules above. Not covered: error and warning
  text, plot appearance, the Python API (`evans.*`), and anything on the *Not in Evans*
  help page.

### Contents

- Analyse: One, two or four panes over one loop, each showing one of 17 views (time and
  frequency responses, root locus, pole-zero map, Routh, step metrics, the classic
  analysis tabs, modern control). *Compare* overlays G, L, T, S, named snapshots and
  `ltiview` systems. The Design tab (Gain, Compensator, PID; `sisotool`, `pidtuner`)
  writes K₂ live, one undo step per drag.
- Model: 79 block types, hierarchical and conditional subsystems, variable- and
  fixed-step solvers (ode45, ode23, ode15s, ode1 to ode5 and others), docked or floating
  scopes, `linearize`. `add_block` and `set_param` take Simulink's parameter names and
  defaults. Saved as `.evx`. Evans asks before it first runs a model from someone else.
- Console: 61 control commands in ten groups, and a MATLAB interpreter: indexing,
  control flow, local functions, cells, structs, tables, dates, `classdef`, package
  folders, ODE solvers, signal processing, statistics, curve fitting, symbolic
  expressions, `.mat` I/O, pictures, and 2-D and 3-D figures whose lines and axes can be
  changed through handles. Lines with `import`, `def` or `**` run as Python. Script
  editor with sections, breakpoints and stepping. Live scripts open `.mlx` and export
  `.tex`, PDF or HTML.
- Projects: A folder (`models/`, `scripts/`, `figures/`, `data/`, `loop.json`) named by
  a `.evproj` file, reopened with its scripts, model and layout; scripts are trusted
  once per project. Its `loop.json` keeps the loop's named snapshots. The Start page
  (Ctrl+0) offers a transfer function, presets, recent files and examples.
- Cedric: An assistant in every side panel, answering about the code, loop or model in
  view through a free OpenRouter model (key from the `OPENROUTER_API_KEY` environment
  variable). Proposed edits and commands run only when confirmed.
- Interface: Day and Night themes, reduced motion, line style as well as colour on
  compared curves, Ctrl+K search over actions, views, blocks, examples and help, Ctrl+/
  for shortcuts. Usable at 1280×720.

### From 0.x

- The Apps menu is gone: the Control System Designer and PID Tuner are the Design tab,
  the LTI Viewer is the panes' *Compare* menus. `sisotool`, `pidtuner` and `ltiview`
  still open them.
- The loop editor is the Analyse side panel's Loop tab; stability and margins are in the
  status bar; theme, title bar, autosave and update checks are in Preferences (Ctrl+,).
- On the Model canvas the wheel zooms and Ctrl+wheel scrolls; before 0.36 it was the
  other way round. The snapshot bar is off by default (View ▸ Snapshot bar).
- Ctrl+Shift+E exports what is shown: the pane, the model diagram or the current figure.
- New models are saved as `.evx`, which releases before 0.20 cannot open; Save As still
  writes `.fmdl`.
- Evans was called FauxMatlab before 0.9; models and settings from that time still open.

### Changed results since 0.35

Releases 0.37 and 0.38 fixed more than 200 wrong answers and raw errors, each with a
test. A script written for an earlier release can give a different result where it
relied on one of these:

- Matrices: `A^0.5` and `2^A` are matrix powers. `A\b` with a non-square `A` gives the
  basic solution. `eig` of a symmetric matrix is in ascending order. A matrix indexed
  with a mask gives a column.
- Data: `imread`, `rgb2gray` and `im2gray` give `uint8`, as the file holds. `histogram`
  and `histcounts` pick MATLAB's bins. `load` inside a function sets the function's
  variables. `"f = " + 0.1` is `f = 0.1`.
- Language: `NaN` in a condition is an error. `max(A, 'omitnan')` is an error; write
  `max(A, [], 'omitnan')`. `rng(0)` gives MATLAB's `rand` stream.
- Control: `kalman` returns `[kest, L, P]`. `ss` outranks `tf` in arithmetic. `set(G,
  ...)` without an output changes `G`. `lsim` uses the method it is given. `pid(Kp, 0,
  Kd, Tf)` filters only the derivative.
- Simulation: `add_block` starts blocks with Simulink's default parameters, so `Sum`
  adds both inputs; saved models load as before. The PID block's `N` is the filter
  coefficient (`Tf = 1/N`). Pulse Generator `PulseWidth` is a percentage of the period.
  `ode1` to `ode5` step by `FixedStep`. A MATLAB Function block that uses `persistent`
  is refused.

The patch notes list every change.

### Known limitations

- Symbolic functions (`syms y(t)`, `f(x) = x^2`) and `dsolve` are not supported. Planned
  for 2.0.
- A script that fills a grid point by point can take minutes.
  Planned for 2.0.
- Simulink models (`.slx`) do not open.
- Not every MATLAB script runs. Of 262 script files from 21 published MathWorks courses,
  114 run from start to finish. Most of the others need symbolic functions, faster
  loops, or a toolbox, Simulink model or file that is not there.

The other known limitations and the full release history are on the site
([issues](https://evans.leongorecki.eu/issues.html#limitations), [patch
notes](https://evans.leongorecki.eu/patch-notes.html)).

## 0.38.7 - 2026-12-24

More of the published MATLAB courses run: tables and dates from `.mat` files, plots
against dates, and the small functions they were missing.

### Added

- `load` reads tables, timetables, strings, datetimes, durations, categoricals and
  `containers.Map` from `.mat` files saved by MATLAB, version 5 and 7.3.
- `pdepe` solves parabolic partial differential equations in one space dimension.
- `lowpass`, `highpass`, `bandpass` and `bandstop` filter a signal in one call.
- `cvpartition` with `training` and `test`; `imcrop`, `imbinarize` and `graythresh`.
- `plot` and the other 2-D plots take datetimes and durations, with dates or times
  along the axis. `xlim`, `xticks` and `XData` take and give them too.
- `retime` for timetables, `imresize`, `viscircles`, and `open` and `edit`, which show
  a file in the app.
- `fit` with `sin2` to `sin8`, `gauss2` to `gauss8` and `'Normalize'`, and
  `plot(f, x, y)` of a fit.
- `'SeriesIndex'` picks a line's colour.
- Package folders: `pkg.f(x)` runs `+pkg/f.m`, and `@pkg.f` is its handle.
- `makedist` with `pdf`, `cdf`, `icdf` and `random`.
- `audioplayer` with `play`, `playblocking`, `stop` and `isplaying`.
- `hggroup`, `gallery` (`'tridiag'` and `'minij'`), `inputname`, `kroneckerDelta`,
  `dataTipTextRow`, `rotate3d`, `optimplotfval` and `isMATLABReleaseOlderThan`.
- A table variable can be a matrix, with several columns.
- Figures can be saved as `.gif`, and `exportgraphics(..., 'Append', true)` adds a frame.
- `fminsearch` calls a function given as `'PlotFcns'` or `'OutputFcn'`.
- `Properties.VariableUnits` of a table, and `'BinMethod'` for `histogram`.
- `whos -file`, `[V, D, W] = eig(A)`, `del2` with a spacing per direction,
  `'SampleRate'` for `timetable`, `'DateLocale'` for `readtable`, the `Extent` of a
  text and the `Vertices` and `Faces` of a patch.

### Fixed

- `imread`, `rgb2gray` and `im2gray` gave doubles from 0 to 255 instead of `uint8`, so
  `im2double` left a picture unscaled.
- `griddedInterpolant` with `'nearest'` extrapolation carried the line on outside
  the grid instead of holding the nearest value.
- `h = fplot(...)` gave an empty array, `fplot(ax, ...)` failed, and
  `fplot([sin(x) cos(x)])` draws a curve for each.
- `legend(h(2:end))`, or any call on a part of a list of handles up to `end`, failed.
- `if x == y` with symbols that differ is false, as in MATLAB; it was an error.
- A table loaded with names such as `Q=0` keeps them.
- `exportgraphics`, `saveas` and `print` failed when a script had drawn two figures.
- `arrayfun` and `cellfun` make a string array when the function returns strings.
- A patch of many faces is one object, not one per face.
- `text` puts several lines given for one point under each other.

## 0.38.6 - 2026-12-23

Tables and other MATLAB objects in `.mat` files.

### Fixed

- `load` warns about each table, timetable, string, datetime, function handle or other
  object it cannot read in a MATLAB `.mat` file. In version 5 files they used to load as
  a struct of raw bytes, under the name `None`, with no message.
- `save -append` refuses to rewrite a `.mat` file holding something Evans cannot read,
  instead of losing it.

## 0.38.5 - 2026-12-23

What stopped published MATLAB courses from running: 21 of them, in linear algebra,
differential equations, finite elements, fluids, signals, statistics, robotics and
quantum mechanics, were gone through script by script.

### Added

- `h = plot(...)` gives a handle: `h.LineWidth = 2`, `ax = gca; ax.XLim = [0 5]`,
  `get`, `set`, `delete`, `findobj`, `isgraphics` and `linkaxes` work on lines, axes,
  figures, labels and legends. `axes`, `line`, `xticks` and `xticklabels` are there too.
- `arguments` blocks, `f(x, Name=value)`, and local functions called by their name alone.
- `categorical` arrays, with `bar` and `histogram` along the categories.
- About 270 functions that were missing. Arrays: `accumarray`, `gradient`, `maxk`,
  `mat2cell`, `toeplitz`, `rref`. Maths: `fft2`, `conv2`, `besselj`, `bvp4c`, `deval`,
  `griddedInterpolant`. Text: `cellstr`, `strings`, `replace`, `extractAfter`,
  `compose`, `sscanf`. Statistics: the density, cumulative, inverse and random functions of 15
  distributions, `movstd`, `pca`. Signals: `square`, `chirp`, `unwrap`, `medfilt1`.
  Control: `dlqr`, `care`, `dare`, `icare`, `idare`, `lyap`,
  `dlyap`, `balreal`, `getPeakGain`. Pictures: `imread`, `imwrite`, `imshow('file.png')`.
- Plots: `spy`, `fsurf`, `fmesh`, `fcontour`, `fimplicit`, `contour3`, `stem3`, `trisurf`,
  `triplot`, `pcolor`, `rectangle`, `streamline`, `streamslice`, `sphere`, `animatedline`.
- Symbolic: `jacobian`, `hessian`, `symsum`, `coeffs`, `vpasolve`, `piecewise`, `assume`,
  `fourier`, `equationsToMatrix`, `rewrite`, and `eig`, `sum` and `round` of formulas.
- `eigs` takes a function handle and its options.

### Fixed

- `clear v` emptied the whole workspace, whatever else was in it.
- `load` inside a function changed the workspace instead of the function's variables: a
  variable the function already had silently kept its old value.
- `load`, `readmatrix`, `readtable`, `fopen`, `imread` and `audioread` find files on the
  path, not only in the current folder.
- `histcounts` and `histogram` pick MATLAB's bins: one per whole number for whole numbers,
  and round edges when you give the number of bins or their width.
- A string column of a table became a cell, so `T.name == "x"` was an error.
- `["a"; "b"] + ["1" "2"]` and a string plus a char matrix.
- `clearvars -except x` cleared `x` as well.
- `[p, S, mu] = polyfit(x, y, n)` and `polyval`'s error estimate were errors.
- `M(1, 2) = a^2` on a symbolic matrix was an error.
- `struct("f", ["x" "y"])` made two structs instead of one, and `string([a b])` of
  formulas gave one char vector.
- `"f = " + 0.1` gave `f = 0.1000` instead of `f = 0.1`.
- A matrix with each row on its own line, `[a b` then `c d]`, was read as commands.
- `solve(..., 'Real', true)` still returned the complex solutions.
- `eigs(A, k, 'smallestreal')` failed on large matrices.
- `sprintf('%.d', 2)` was an error, and `syms t` did not work inside a function.
- `char(@sin)` gave the name of a Python object instead of `sin`.
- `&`, `|` and `~` between symbolic conditions, `A\b` of a symbolic system that is not
  square, and `fplot(x, y)` of a curve were errors.
- `fill(x, y, 'r', 'FaceColor', 'b')` ignored the second colour.
- Live scripts: some closed with an error on opening, and text between the lines of a
  loop, an `if` or a function cut it in half.
- `.mlx` functions beside a script are found.
- The *Not in Evans* help page listed about 70 functions Evans has.

## 0.38.4 - 2026-12-23

Fields, tables and dialogs that were cut off or empty, found by looking at every
screen at several window sizes.

### Changed

- The model Evans opens with is never asked about when you close or replace it,
  edited or not. Once saved to a file it is asked about like any other.

### Fixed

- The up and down buttons of the Stop and Step boxes on the Model tab were
  empty on Windows. Every number box now draws its own arrows.
- The boxes of `inputdlg` showed only the top half of what was typed.
- Cedric's Ask and Clear buttons were cut off at the edge of the side panel.
- Table headers and buttons keep ζ, ωn, λ, τ and G(s) as written. They were put
  in capitals, so ζ read Z.
- The PID tuning window opens tall enough for its results, and dialogs can no
  longer be made so small that their fields overlap.
- The explanations on the Modern control tabs wrap, and table headers and
  values there and in System overview are no longer cut.
- The pickers above each Analyse plot show their whole text when there is room.
- The labels of a peak (tp, Mp, Ms) are no longer cut by the top of the plot.
- Edit block is greyed out until a block is chosen, and follows a preset, an
  undo or a console command that changes that block.
- The fields of the Properties panel and of Preferences stay together instead
  of spreading over the height.
- The Estimation tab points to the Design tab by its name.

## 0.38.3 - 2026-12-23

A security fix and a bug-fixing release: more than 140 wrong answers and raw
errors fixed, each with a test. Update before opening files you did not make.

### Security

- Opening a model or a live script no longer runs code it contains. Evans asks
  before the first run of a model from someone else, and remembers the files
  you save or trust.

### Fixed

- After a crash, a second unsaved model or live script is kept and offered at
  the next start. It was deleted.
- Ctrl+S saves in a live script, and File > Save acts on the tab in front.
- A failed update no longer lets the window close without asking about unsaved
  work.
- Save follows a file renamed in the Files tab and a model saved with
  `save_system`, and asks before replacing a file changed on disk.
- `save` and `load` keep whole numbers as doubles and the shape of cells.
- On macOS and Linux, commands take a full path: `save /tmp/x.mat`, `cd /home`.
- Undo keeps model scripts and console edits, and dragging several blocks moves
  them all.
- An Integrator after a Transport Delay gives the right answer with
  variable-step solvers. It stayed at zero.
- Vector signals keep every channel through blocks with state.
- `bode` finds sharp resonances and notches, the Nyquist verdict counts poles on
  the axis, and step times are right for slow systems and repeated poles.
- Discrete models keep their sample time through `minreal`, `canon` and
  `balred`, and Analyse refuses them instead of showing them as continuous.
- `kalman` takes the last inputs as noise, `stepinfo` honours its options and
  `ilaplace` keeps Dirac terms.
- A script that closes and rebuilds the open model starts from an empty one. It
  edited the old diagram.
- `linearize` reads workspace variables and runs InitFcn, as `sim` does.
- `set_param` with `Name` renames a block and keeps its wires.
- Damaged window settings or a damaged recovery file no longer stop Evans from
  starting, and a damaged `loop.json` is refused with a message.
- A save that fails part way leaves the old script or live script as it was,
  and a loop or report that cannot be written says so.
- An unexpected error is shown and written to `evans.log`.
- Fields added to model and loop files by a later 1.x are kept when saving.
- `.m` files in the old Windows encoding, or with a byte order mark, open, run
  and save with their accents.

### Changed

- `add_block` uses Simulink's default parameters: `Sum` adds both inputs, and
  Saturation, Dead Zone and others start with Simulink's values. Saved models
  load as before; scripts that relied on the old defaults must set them.
- The portable copy opens the release page for an update. It used to run the
  installer, which made a second copy.
- Builds include the licences of the libraries they contain, linked from
  Help > About, and use pinned library versions (`constraints.txt`).
- The README and site say that copies may be shared once Cedric is taken out.

## 0.38.2 - 2026-12-21

The first published release since 0.37.0: 0.38.0 and 0.38.1 failed CI and were
not released, so their fixes ship here. CI installs the newest python-control,
numpy and scipy, where five console cases gave a different answer than with
the versions they were tested on. Evans now handles them itself.

### Fixed

- `tfdata` of a MIMO state-space model gives cell arrays, as `tf` does.
- A SISO model plus or minus a matrix is expanded to the matrix's size:
  `tf(1,[1 1]) - [1 2]` is a 1×2 model, where it was a raw error.
- `errconst` given something other than a model says so.
- `initial` with an initial state of the wrong length says so.
- `lsqnonlin`, `lsqcurvefit`, `fsolve` and `fminunc` refuse a `FUN` that is
  not a function, as `fmincon` does.

## 0.38.1 - 2026-12-12 (not released, see 0.38.2)

A bug-fixing release: three more rounds of the bug-fixing loop fixed about 100
wrong answers and raw errors, each with a test.

### Fixed

- Indexing: a matrix indexed with one subscript takes the index's shape
  (`x(x>5)` is a column); deleting every element keeps the row shape; empty
  masks, `find(0)` and `strfind` with no match give a real `[]`; empty struct
  arrays keep their fields.
- The language: variables named `str`, `list`, `len`, `id` or `range` are kept;
  anonymous functions capture variables when they are made, nested ones too;
  the `catch` variable stays after `try`; a global declared at the prompt is
  shared with functions; `clear` resets persistents and brings back `s` and
  `pi`; `NaN` in `if` or `&` is an error, as in MATLAB; recursion stops at 500
  calls with MATLAB's message; `x = f()` for a function with no outputs is an
  error; `0:0.1:0.3` ends at exactly 0.3.
- Numbers: complex results with a
  zero imaginary part are real; `linspace(a,b,1)` is `b`; `rng(0)` gives
  MATLAB's `rand` stream; `save` and `load` keep imaginary parts and
  `-struct`.
- Strings: string arrays through `unique`, the set functions, `reshape`,
  `strcat`, `sprintf`, `for` and `arrayfun`, and growing a string array.
- Control: `ss` outranks `tf` in arithmetic and interconnections; `feedback`
  checks its sign; `tfdata` of MIMO models; `gram` of discrete models;
  `InputName`, `OutputName` and `StateName` in the constructors and in the
  display; `stepinfo` of discrete models; `c2d` with `c2dOptions`.
- The simulator: `FixedStep` and `MaxStep` are honoured by `ode1` to `ode5`;
  Pulse Generator `PulseWidth` is a percent of the period; `sim` with a stop
  time of 0; `find_system` with `'Type','block'`; `linearize` by model name.
- Display: 1×1 arrays, empty arrays, function handles, static gains,
  `format long` and `short g` with large values, nested structs, char matrices
  and Maps in cells; `help` of a function file prints its comment block.
- Many more raw Python errors from unusual arguments now read like MATLAB's.

## 0.38.0 - 2026-12-12 (not released, see 0.38.2)

A bug-fixing release: two rounds of the bug-fixing loop fixed about 60 wrong
answers and raw errors, each with a test, and a project now keeps its snapshots.

### Added

- A project's `loop.json` keeps the loop's snapshots; they open, close and
  come back from crash recovery with the project.
- `strvcat`; char matrices join with `[A; B]`, `cat` and `vertcat`, and
  `isequal`, `num2str` and `sprintf('%s', A)` take them.
- Model properties `InputName`, `OutputName` and `StateName` can be set;
  `Numerator` and `Denominator` of a MIMO `tf` too; `set(G, ...)` without an
  output changes `G`; `get(G)` returns every property.
- `format long e`, `format short e`, `format bank`, `rat`, `hex`, `short g`
  and `long g`.

### Fixed

- Wrong answers: arithmetic on logical arrays (`[true true]+[true true]` is
  `2 2`); `==` and `>` on a char matrix; `eig` of a symmetric matrix is
  ascending; `A\b` for a non-square `A` is the basic solution; `end` inside a
  call in an index (`x(round(end/2))`); `kalman` returns `[kest, L, P]`;
  `stepinfo` of a negative-gain or discrete model and its Undershoot;
  `pid(Kp,0,Kd,Tf)` filters only the derivative; `format long` digits and
  `format short` e-notation and scale factors; display of one-field structs
  and cells; int and single kept by `cellfun`, `arrayfun`, `plus` and many
  others; `damp` writes `Inf`.
- Raw Python errors now read like MATLAB's: MIMO operations that need Slycot,
  improper transfer functions, arguments that are not models, `'a':'e'`,
  static-gain `step`, field assignment on a non-struct, and more.
- The title bar's search field lost its left edge at 125 % scaling; a root
  locus added empty legend rows.

## 0.37.0 - 2026-12-05

A bug-fixing release: about 70 wrong answers and raw errors found by running
Evans against MATLAB's documented behaviour, fixed with a test each.

### Added

- `set` and `get` for models, writable model properties (`G.Ts = 0.1`,
  `P.A = ...`, `G.Numerator = {...}`; they return a changed copy), and
  `c2dOptions` with `'PrewarpFrequency'` for Tustin.
- `histcounts` and `histogram` take `NumBins`, `BinWidth`, `BinEdges`,
  `BinLimits` and `Normalization`; `find(x, n, 'last')`; extra parameters
  after the options in `ode45`, `ode23`, `ode15s` and `ode23s`.
- `warning('off'|'on'|'query', id or 'all')` works, and `warning(s)` restores
  a saved state.
- Real Simulink parameter names in `add_block`/`set_param`: Step `Time`, the
  Relay's switch and output values, Rate Transition `OutPortSampleTime`, Sum
  `'|+-'`.

### Fixed

- Wrong answers: `x(i) = []` on cell and struct arrays; `tf` with cell
  numerators and denominators (now MIMO); MIMO `step`/`impulse` output shape;
  `lsim` ignored its method; `A^0.5` and `2^A` (now matrix powers); int64
  arithmetic is exact; `sprintf('%d', 'a')` gives 97; real zeros and poles are
  real; `tf == tf`; `G'`; `zpk(ss)`; `allmargin` returns a struct;
  `[s.f] = deal(...)`; the index of `max`/`min` along dim 2; `std` of one
  value is 0; `single` is kept by `mean`, `std`, `interp1`, `eye`, `rand` and
  others; `strcat` keeps trailing spaces in strings; `error(id, fmt)` formats
  its message; `sum([], 1)` and empty `regexp` sizes; N-D cells in `[c, c]`,
  `cat`, `repmat`, `circshift`, `sort`, the flips, `num2cell` and `cellfun`.
- The PID block's `N` is the filter coefficient (`Tf = 1/N`); it was used as
  `Tf`. `sim(..., 'SaveOutput', 'off')` drops `yout`.
- Display: comma-separated lists, `[1.5 2]`, N-D arrays (printed twice), `damp`'s
  `-0`, `ss` models (now labelled like MATLAB's), empties, and an unspecified
  sample time (`-1`).
- Raw Python errors replaced by MATLAB's: `step(c2d(G, 0.1))` and `impulse`
  of any discrete model now work; `c2d 'foh'`; mixed sample times;
  assignment size mismatches; `c(:) = {0}`; singular `A\b`; `conv([], ...)`;
  `~'a'`; `exp(-tf('s'))`; `feedback(G, [])`; `evalfr` of a MIMO model; numpy
  warnings no longer reach the console. Caught errors are `MException`
  objects with identifiers such as `MATLAB:badsubscript`.

### Changed

- A MATLAB Function block that uses `persistent` is refused at compile: its
  state advanced on every solver call, not once per step. Use a Unit Delay or
  Memory block until it is supported.
- `max(A, 'omitnan')` and the other flags in the two-argument form are an
  error, as in MATLAB; write `max(A, [], 'omitnan')`.

## 0.36.0 - 2026-12-01

### Added

- Model canvas: a dot where wires from one output part, a break in the
  vertical run where two different signals cross, and Ctrl+drag on a wire
  to pull a branch out of it (it follows the wire to where it was grabbed
  and turns off there; one undo step).

### Changed

- The Model canvas zooms with the plain wheel, around the cursor, and scrolls
  like a page with Ctrl+wheel (Ctrl+Shift+wheel: sideways). It was the other
  way round.

## 0.35.4 - 2026-11-30

### Fixed

- The narrowed Stop and Step boxes still clipped their last character on
  some displays. They now leave room for three more digits in their own
  font, and never grow past their normal width.
- The title in the title bar sat about 2 px off the menus' line; it is in
  the menus' font now.

### Changed

- Save As is its own small arrow beside Save on the Model toolbar, so the
  hover frame shows which one a click will hit.

## 0.35.3 - 2026-11-30

### Fixed

- On Windows, the Model toolbar's narrowed Stop and Step boxes cut their own
  text ("3.0(" for 3.000, "ito" for auto): the frame around the text is wider
  there than the fixed width assumed. It is measured now.

### Changed

- Site: a new overview video on the home page, made with /brag from 0.35.2.

## 0.35.2 - 2026-11-30

### Changed

- The Model toolbar on a narrow window gives up room before it hides entries
  behind More: first the Stop and Step boxes shrink to their text, then Undo
  and Redo, then Linearise, show only their icons (the name is in the
  tooltip). Save As is in a small menu on Save.
- The snapshot bar is off by default (View ▸ Snapshot bar).
- The project's name in the title bar is in signal yellow.
- Help ▸ About no longer mentions a course. It lists the libraries Evans is
  built on and links to Walter R. Evans's Wikipedia page, the Evans home page
  and Ko-fi.
- Site: shorter home, tour and install pages.

### Fixed

- At launch the Start page's rail button showed a blue focus frame; the
  numerator field has the focus instead.
- The search palette stayed open after a click on the title bar or outside
  the window.

## 0.35.1 - 2026-11-30

### Fixed

- The Design side panel was cut off at its 240 px minimum width. The Gain and
  Compensator pages now fit: shorter button labels ("K for ζ", "K for
  overshoot", "K for peak of T"), form rows that wrap, and a stack sized to
  the page in view. The PID page scrolls sideways there.
- The help window's title read "Evans help · Evans Help"; it is "<page> —
  Evans Help".

## 0.35.0 - 2026-11-30

0.34.0, 0.34.1 and 0.34.2 were tagged but never published: their automated
tests crashed on Windows. 0.35.0 contains all three and the fix.

### Fixed

- Evans could crash, rarely, with a heap corruption or an access violation
  (seen on Windows): Python's garbage collector could start in the middle of a
  Qt call, while Qt painted or listed its windows, and delete a widget Qt was
  still using. Collection now runs only from the event loop, between events
  (`evans.ui.collector`); reference counting still frees almost everything at
  once.

### Changed

- Ctrl+Shift+E exports what is on screen: the analysis pane on Analyse, the
  diagram on Model, the current figure on Console (File ▸ Export ▸ *Export
  what is shown…*). It used to export the analysis pane from every workspace.

## 0.34.2 - 2026-11-30

0.34.0 and 0.34.1 were tagged but never published: their CI failed. 0.34.2 is
0.34.1 with the fixes below.

### Fixed

- A simulation's solver thread belonged to the Model tab, and closing it gave
  up waiting after 2 s. A tab deleted while a slow solver step was still
  running destroyed the running thread, which takes the process down (on
  Windows, heap corruption). The thread now outlives its tab until the run
  ends, and every run still going is stopped when Evans quits.
- Two tests waited a fixed time for work done on another thread and failed on
  slower CI machines; they wait for the result now.

## 0.34.1 - 2026-11-30

Fixes from a hand check on a real screen (Windows, 125 % scaling, 1280×720,
Day and Night).

### Added

- The suite runs in parallel: `python -m pytest -n 12` takes about 4 minutes
  instead of 22 (pytest-xdist, in the `dev` extra). The plain run stays the
  reference before a release.
- *Restore snapshot* in search (Ctrl+K).

### Fixed

- Wrong reading: the frequency view drew the closed loop's resonant peak `Mr`
  on the open-loop plot, at a point on no curve, and with no resonance at all
  it showed the low-frequency end as one ("Mr=0.5" at ω = 0.01). `Mr` is now
  reported only for a real peak above |T(0)|, and drawn on the |T| curve when
  that overlay is on; otherwise the readout and the report say "no resonant
  peak".
- The Routh table raised an error for a pure-gain loop, whose characteristic
  polynomial is a constant.
- A snapshot taken in the Design view could not be restored: it was kept apart
  from the window's snapshots. There is one store now, so it is listed in the
  snapshot bar, restorable and comparable everywhere.
- The Design view's compared step responses ended at different times; they
  share one time axis.
- Tables cut their contents: the System view's poles and zeros (with a
  sideways scrollbar), the metric names in the Time and Performance views (two
  rows both read "Settling time t…"), and a card title. They fit their column
  now, with the full name as a tooltip.
- Comparing many curves piled their characteristic labels on top of each
  other; past four curves every curve keeps its marks, and only the first is
  labelled (hover shows the rest). Settling-time labels no longer cover the
  step curve.
- Notation: ωd, ωn and Kmax were shown with underscores, and the Routh rows as
  "S^1"; they read ω<sub>d</sub>, K<sub>max</sub> and s¹ now. Table headers no
  longer uppercase Greek letters (ωn showed as ΩN, ζ as Z, τ as T).
- Pole-zero maps had no margin, so poles at the edge of the range sat on the
  frame.
- The Start page's G(s) fields only looked filled in: Analyse with nothing
  typed now uses the example shown, instead of reporting both fields empty.
- Keyboard focus was invisible on the Start page's Analyse button and in the
  side panels (tabs, buttons, tables, the close button); it shows a frame
  like everywhere else.
- A small empty window could flash up beside the splash screen at start-up: a
  button, a combo box and the block palette were shown before they had a
  parent.
- When the last project could not be found at launch, Evans opened without it
  and said nothing; the status bar now says so.

## 0.34.0 - 2026-11-29

### Added

- 19 functions, each with a help page: `range`, `rms`, `bounds`, `vecnorm`,
  `normalize`, `rescale`, `cummax`, `cummin`, `sec`, `csc`, `cot`, `asinh`,
  `acosh`, `atanh`, `sind`, `cosd`, `tand`, `expm1` and `log1p`.
- Calling forms MATLAB accepts: `max`/`min` over several dimensions
  (`max(A, [], [1 2])`) and with `'includenan'`; `cumsum` and `cumprod` with
  `'reverse'`; `mode(x, 'all')`; `linspace` with vector end points;
  `repmat` of text to several rows.
- `docs/ROADMAPv2.md`, the plan after 1.0, for review.
- `help` lists the commands and `help name` shows one page's summary;
  `help_fm` still works.
- A Scope block can *Open at simulation start*; the four examples have one on
  their scope, so pressing Run shows the result (the windup example shows
  both loops on one scope).
- The Model workspace has a Files tab, the same project tree as the Console's.
- Opening a `.mlx` from the Files tab, a drop or Recent files opens it in the
  Live tab; figures and PDFs open in the system's viewer.

### Changed

- The Start page is redesigned: it fills the window up to 1360 px; the
  transfer function is typed as a fraction beside *Analyse*, with the preset
  plants as small chips under it; recent projects and files are one-line rows
  with the folder shortened in the middle; the examples are a gallery whose
  pictures show the diagram's blocks and wires, sharp on high-density screens.
- Growing a matrix by a row or a column, or a column vector, takes linear
  time; growing text is much faster; passing an array to your own function no
  longer copies it unless the function writes to it.

- Dragging the gain slider or the locus target updates the panes about 30
  times a second, moving the curves in place, with the full redraw on release;
  the panes no longer flash during a drag.
- In a project, the scripts a model runs ask for trust once per project, not
  at each run; scripts outside the project still ask per model.
- Cedric's conversation marks your questions on an accent band, apart from
  its replies.
- A docked scope widens the side panel enough to show its plot.

### Fixed

- A small window flashed up for a moment each time the Start page opened.
- Changing the theme after the Start page had drawn its pictures raised an
  error, as did the same pattern in four other places.
- Wrong answers: `max(NaN, 1)` was NaN where MATLAB skips the NaN and gives 1;
  `asin(2)` and `acos(2)` were NaN where MATLAB gives a complex result.
- Wrong reading: a log frequency axis could be labelled "(x1000)" while its
  ticks showed the real values. Plot axes no longer add a scale prefix.
- A console plot opened as a strip about 40 px tall; the figure area now
  takes a readable share unless you have dragged it.
- The Analyse pane's response menu cut its text mid-word; it ends in "…" and
  shows the full name as a tooltip.
- Search (Ctrl+K) listed unrelated presets and recent files; a match must now
  be close to what you typed.
- The analysis panes' menus cut their text mid-word beside their icon; they
  end in "…" now.
- The Bode plot's peak, crossover and bandwidth labels were drawn on top of
  each other.
- An empty folder in the Files tab, once opened, could not be closed again.
- Opening a file Evans cannot read showed a Python codec error; it now says
  which kind of file it is and how to reveal it.
- Switching the response in the LTI Viewer (and replacing a plot in a pane,
  a console figure or a scope) briefly left the old plot as a window of its
  own; it now goes away cleanly.
- Characteristic labels on a plot comparing several curves overlapped or ran
  off the edge; they are kept apart and inside the plot. A value that rounds
  to zero no longer prints as "−0.0".
- Quick insert on the Model canvas matched scattered letters ("gai" listed
  SignalBuilder); it matches as search (Ctrl+K) does.
- The Live tab's toolbar hid Save behind an empty, unclickable overflow box
  at narrow widths; it now has a "More" menu like the Model toolbar.
- The *Satellite* preset was the same plant as *Double integrator* and is
  gone.
- A recent file whose folder was briefly unreachable (an unplugged drive, a
  cloud folder still syncing) was dropped from the recent list for good.
- Flipping an analysis pane past a view before it had drawn (Time, Frequency,
  Stability, Performance, Design) left that view's first refresh queued; it
  then ran on the deleted view and logged an "already deleted" error, and in
  the suite it crashed. Every delayed refresh now belongs to its widget and
  is dropped with it.
- Plot commands, dialogs and `ltiview`/`sisotool`/`pidtuner` reach the
  window through globals that kept pointing at a deleted console or window;
  each hands them back as it is deleted.
- The test suite ran three times slower than it should (74 minutes): with no
  event loop running, every widget handed to `deleteLater` stayed alive. It
  now deletes them after each test and takes about 33 minutes. Tests that
  style the window no longer leave the styling on for the tests after them.

## 0.33.0 - 2026-11-29

### Added

- `ode45`, `ode23`, `ode15s` and `ode23s` take the `Events`, `Mass` and
  `Jacobian` options: `[t, y, te, ye, ie] = ode45(...)` returns the events,
  a terminal event stops the integration there and `direction` filters
  crossings (`sol.xe`, `sol.ye`, `sol.ie` too); a constant, `M(t)` or
  `M(t, y)` mass matrix is solved as `y' = M \ f` (a singular one says the
  problem is a DAE, which Evans does not solve); the stiff solvers use a given
  Jacobian.
- New functions, each with a help page: `genpath`, `path`, `pathsep`,
  `filesep`, `tempdir`, `tempname`, `mfilename`, `matlabroot`, `version`,
  `ver`, `lastwarn`, `getReport`, `assignin` (`'base'`), `run` and
  `nargout`. `nargin('f')` and `nargout(@f)` work inside a function, negative
  for `varargin`; `run` changes into the script's folder and back.
- `fread` precision strings: `'*uint8'`, `'uint8=>char'`, `'int16=>int32'`,
  `'*char'`, keeping the class.
- The edge probe runs over every console function as part of the tests, so a
  raw Python error reaching the user fails the build.

### Fixed

- Wrong answers: `min` and `max` of a matrix returned NaN along a row or
  column that had one (`min([4 NaN; 1 5])` was `[1 NaN]`); `round` of a
  complex number dropped its imaginary part; `polyder` and `polyint` dropped
  complex coefficients; `sort` of a char matrix left it unsorted;
  `sprintf('%d', Inf)` and `mat2str` wrote `inf`, `nan` and `j` where MATLAB
  writes `Inf`, `NaN` and `i`.
- `inv` of a transfer function or state-space model gives the inverse model
  instead of a numpy error; `max`/`min` take `'omitnan'` after `dim`;
  `int2str` of NaN, Inf and text works; `mod` and `rem` of complex numbers say
  "Argument must be real."; `warning(id, fmt, ...)` takes an identifier.

## 0.32.1 - 2026-11-29

### Added

- Preferences ▸ Appearance ▸ *Reduce motion* makes the search field open and
  close without its animation.
- A "Known limitations" section in the README and on the site's known-issues
  page: what MATLAB code Evans does not run yet, and the three small numeric
  differences from MATLAB.

### Changed

- Comparison plots tell curves apart by line style as well as colour from the
  second curve on (solid, dash, dot, dash-dot…), and Day's amber plot line is
  darker (`#a17f09`, 3.46:1 on the plot background, was 2.73:1).
- The classic analysis tabs (System, Time, Frequency, Stability, Performance,
  Design) draw their groups as the design system's cards.

### Fixed

- Wrong answers: a `char(0)` inside text vanished when indexed
  (`t(5) = 'e'; t(3)`); `[zeros(2,0), 1]` and `[zeros(1,0); 5]` quietly
  dropped the empty block, where MATLAB stops with "Dimensions of arrays being
  concatenated are not consistent."; `zeros(1,0)`, an empty `find` on a row
  and `x(x > 9)` of a row are 1×0, not 0×0.

## 0.32.0 - 2026-11-29

### Added

- A Start page, the first workspace (Ctrl+0; Analyse, Model and Console stay
  Ctrl+1 to Ctrl+3). Type a transfer function and press *Analyse*; start or
  open a project, or pick a recent one (a missing folder is marked); reopen a
  recent model or script; open an example from a card with a picture of its
  diagram; load one of the seven preset plants; or follow the links to the
  documentation, the shortcuts and these notes. Preferences ▸ *On launch*
  chooses between the Start page and reopening the last project.
- `nichols` with outputs; `bode`, `nyquist` and `nichols` with outputs take a
  MIMO model and return ny×nu×N.

### Changed

- Growing an array one element at a time (`a(end+1) = v`) takes linear time
  instead of quadratic, and about forty library functions (`reshape`, `sort`,
  `find`, `diff`, `interp1`…) no longer copy an array a loop is filling.
- `save` without a variable list saves every variable it can and warns once
  for each one it cannot write, naming its class.

### Fixed

- Wrong answers: `repmat` of a cell gave a numeric matrix, `sort` of a cell of
  text gave a char array, `circshift` of a cell gave a double array, and
  `repmat` of a struct gave an object array; all now keep their type, and
  `[B, I] = sort(c)` and `'descend'` work on a cell of text.
- An empty cell keeps its size (`cell(2, 0)'` is 0×2) through transpose,
  concatenation, `reshape`, indexing, `repmat`, `cat`, `sort`, `circshift`,
  the flips and `cellfun`/`arrayfun`; joining one with a block of the wrong
  size stops with MATLAB's "Dimensions of arrays being concatenated are not
  consistent."
- `char` of a datetime or duration array is a padded char matrix, one row per
  element, not a cell.
- Plotting a MIMO model with `bode`, `nyquist` or `nichols` says it is not
  supported, instead of a raw error or (for `nichols`) a wrong plot.

## 0.31.1 - 2026-11-29

### Fixed

- Wrong answers: `x = s.a` of a struct array (and `x = c{:}`) stored the
  whole list instead of its first value, and an empty list now stops with
  MATLAB's "Insufficient number of outputs" error; `[mag, ph] = bode(G, w)`
  and `nyquist`'s outputs are 1×1×N, as in MATLAB; `string` of a datetime or
  duration is a string, and `string(d, fmt)` and `char(d, fmt)` use `fmt`;
  `diff(x, n, dim)` takes `dim`; `cell(2, 0)` is 2×0, not 0×0; a struct as
  an `if`, `while`, `&&` or `||` condition is an error, as in MATLAB.
- Comparing two different integer classes (`int16(2) > int8(1)`) works, and
  exactly; it was refused with an error naming `+`.
- `ss(A, B, C, 0)` expands a scalar `D` to every output and input.
- `nichols` returns `[mag, phase, w]`, and `bode(G, 2)` takes a scalar
  frequency instead of crashing.

## 0.31.0 - 2026-11-29

### Added

- Projects: a folder of ordinary files (`models/`, `scripts/`, `figures/`,
  `data/`, the loop in `loop.json`) with a small `<name>.evproj`. File ▸ New ▸
  Project…, Open project… and Close project; Save on Analyse writes the loop in
  place and the title marks it unsaved with ●; the console starts in the
  project folder with its scripts on the path, and `open_system('name')` finds
  `models/name.evx`; the Console's new Files tab shows the folder; reopening a
  project brings back its scripts, model, workspace and panes. The installer
  and the macOS bundle open `.evproj` files. Without a project nothing changes.
- New functions: `xor`, `rot90`, `typecast`, `complex`, `ismatrix`, `strtok`,
  `union`, `intersect`, `setdiff`, `normest` and `covar`, each with a help page.
- `[r, c, v] = find(...)` and `[C, ia, ic] = unique(...)`; `unique` takes
  `'stable'`, `'first'`, `'last'` and `'rows'`.
- Calling forms MATLAB accepts: `ss2tf(A, B, C, D, iu)`, `tf2ss(num, den)`,
  `lqr(A, B, Q, R)`, `weekday` of a `datenum` or date text, `zeros` and `ones`
  with `'logical'`, and the `'omitnan'` and `'includenan'` flags of `sum`,
  `mean`, `median` and `std`. `allmargin` also returns MATLAB's field names
  (`GainMargin`, `PhaseMargin`, `DMFrequency`, `Stable`).

### Changed

- Opening or closing a project first settles unsaved work, then closes the
  open scripts and model, so the next project starts with only its own files.

### Fixed

- `unique` of a column or a matrix gave a row (MATLAB gives a column), kept
  only one `NaN` (MATLAB keeps each), and failed on text and cell arrays of
  text.
- `s(2).x = 1` on a struct array now adds `x` to every element, as in MATLAB.
- `rot90` and the set functions keep an integer input's class.

## 0.30.9 - 2026-11-28

### Fixed

- No console function lets a Python error reach the user any more, for the
  awkward inputs `tools/probe_edges.py` tries (0 of 18,648 calls, from 1,148
  distinct errors before 0.30.8).
- Text is read as its character codes where MATLAB does: `sum('abc')` is 294.
  A string, cell, struct or function handle where a number is needed gives
  MATLAB's "Undefined function ... for input arguments of type" error.
- Inputs MATLAB accepts that crashed now give MATLAB's answer: a scalar to
  `flip`, `sort`, `fftshift` and `diff`; an empty `fft`, `norm` and `rank`;
  a singular `inv` (warns, `Inf`); `jet(-1)`; `mat2str(A, n)`; `sort` of
  text; `stepinfo` of a matrix; `NaN` to `lu`, `qr`, `sqrtm` and `logm`;
  `fzero` by function name; `tf(K)` and `ss(D)` as static gains.
- Wrong answers: `ss(3)` was a number, `norm(x, 'abc')` quietly gave the
  2-norm, `struct('a')` was an empty struct, and `v({1})`, `'abc' + {1}` and
  `~{1}` read a cell as its contents.

## 0.30.8 - 2026-11-28

### Fixed

- A function given an argument of the wrong type (a struct, a cell, text
  where a number is needed) stops with an error that names the function,
  instead of a Python message such as "float() argument must be a string or
  a real number". This covers about 230 functions.
- Size arguments work as in MATLAB: `zeros([])` is `[]`, `zeros([1;2;3])` is
  1-by-2-by-3, a negative size counts as 0, and a size that is not a number
  gives "Size inputs must be numeric." The same holds for `ones`, `nan`,
  `inf`, `true`, `false`, `rand`, `randn`, `cell` and the like.
- A `dim` argument must be a positive whole number, or `'all'` where MATLAB
  allows it, for the reductions, `max`, `min` (which now take `'all'`),
  `cumsum`, `flip`, `sort`, `size`, `cat`, `fft` and `trapz`.
- `sort(A, 'all')` returned `A` unsorted without an error.

### Added

- `tools/probe_edges.py` calls every console function with awkward inputs
  and lists each Python error that would reach the user. Its first run found
  320 functions with such errors; this release fixes about half.

## 0.30.7 - 2026-11-28

### Fixed

- A Saturation-limited Integrator no longer makes the solver restart over and
  over at its limit. It now stays held at the limit until its input turns back,
  as Simulink's does. The `pid_saturation` example restarts 5 times instead of
  51 and runs about four times faster, with the same results.
- A function output that the caller asks for but the function never assigns
  stops with MATLAB's "Output argument ... not assigned" error; it came back as
  `[]`.
- `[c{:}]` over a cell of structs, and `[s, t]` of two structs, give a struct
  array; they gave a cell.
- `single(1) + int8(1)` is an error, as in MATLAB.
- Arithmetic on text uses the character codes: `'abc' + 1` is `[98 99 100]`.
  `char` of a cell or of several arguments builds a padded char matrix, and
  `fliplr` of text or a cell keeps its class.
- `str2num('[1 2 3]')`, `str2double('abc')` (`NaN`), `str2double` of a cell,
  `mean(A, 'all')`, `norm(G, 2)` and `norm(G, Inf)` of a model,
  `zeros(3,0) * zeros(0,2)` and `toc(t0)` used as an argument give MATLAB's
  answers instead of Python errors.
- `save` inside a function saves the function's variables.

## 0.30.6 - 2026-11-28

### Fixed

- `clear` inside a function clears the function's own variables. It did
  nothing to them and deleted the caller's workspace variables of the same
  name instead. `clearvars -except` works there too.
- A variable assigned and then cleared in the same script is undefined, with
  MATLAB's message, instead of a Python `NameError`; `pi = 3; clear pi; pi` is
  3.1416 again.
- A library function called with too few or too many arguments says "Not
  enough input arguments." or "Too many input arguments." instead of a Python
  error (`fft()`, `ode45(f,[0 1])`, `fzero(f)` and the rest).
- `[A,B,C,D] = butter(...)`, and the same for `cheby1`, `cheby2` and `ellip`,
  return the state-space matrices.
- `save` names the class it cannot write instead of saying the variable was not
  found.
- `cd ..` and `cd .` work as commands. `all(x,'all')` works, and a `dim` that is
  not a positive whole number is an error.
- `ceil`, `log10`, `log2` and the relational operators give MATLAB's errors for
  text, cells and mismatched sizes, compare complex numbers by their real part,
  and keep `single`.
- `addpath` warns about a folder that does not exist and refuses a cell or a
  number.

## 0.30.5 - 2026-11-28

### Fixed

- `load` keeps a variable's class: an `int8`, `uint16` or `logical` saved with
  `save` came back as `double`.
- `all` and `any` of a matrix test each column and return a row, as in MATLAB;
  they returned one value for the whole matrix. `all('')` is 1.
- `trapz` along dimension 2 returns a column, `trapz(A, 2)` and `trapz(5)` work
  (they failed), and an `X` of the wrong length is an error.
- `struct2table` returns a real table: `istable`, `T.a`, `T(1,:)`,
  `table2struct`, `table2array` and `summary` work on it, with the `'AsArray'`
  and `'RowNames'` options.
- `fzero` honours `TolX` and `Display`, sets `exitflag` as MATLAB does (1, -3,
  -4, -5 or -6, returning `NaN` when the search fails) and fills `output` with
  the iteration and call counts and the message.
- Inputs that gave a wrong answer now give an error: `interp1` with repeated
  sample points, `findpeaks` on a matrix or with an unknown option, and a
  vector-valued function passed to `fminsearch`, `fzero` or `fminbnd`.
- `ode45` and the other solvers warn about each `odeset` option they do not
  support, such as `Events`, instead of ignoring it silently.
- `nan(2,3)`, `inf(2,'single')`, `nan('like',x)` and the other sized forms
  work; only the plain constant did.
- `x^2` overflowing gives `Inf` instead of a Python `OverflowError`, and a table
  column of arrays displays.

## 0.30.4 - 2026-11-24

### Added

- Help pages for 30 functions that had none: `audioread`, `audiowrite`,
  `audioinfo`, `sound`, `soundsc`, `fft`, `ifft`, `filter`, `freqz`, `findpeaks`,
  `butter`, `cheby1`, `ellip`, `interp1`, `trapz`, `ode45`, `fzero`, `fminsearch`,
  `save`, `load`, `cd`, `pwd`, `addpath`, `all`, `ceil`, `log10`, `log2`, `gt`,
  `nan` and `struct2table`. Each page says what Evans does today, limits
  included, and its example is run by the tests. These were the functions the
  site and README advertise; 191 more without a page are ranked in
  `docs/HELP_GAPS.md`.

### Changed

- The site's Known issues page lists the bugs found while writing the pages:
  `all`/`any` of a matrix, `load` turning integer and logical variables into
  doubles, `struct2table` not returning a table, `nan(2,3)`, and the others. No
  behaviour changed in this release.

## 0.30.3 - 2026-11-24

### Fixed

- A struct array's field is now a comma-separated list. `{s.a}` of a 1x2 struct
  array was a 1x1 cell holding a tuple, `[s.a]` of text failed, and `f(s.a)`
  received one argument instead of two. A field in a cell literal, a matrix row
  or an argument list now gives one value per element, as in MATLAB.
- `[a, c{:}] = f()` and `[d{:}, b] = f()` work: the list takes as many outputs
  as it names. They failed with "The number of outputs should match the number
  of inputs".

## 0.30.2 - 2026-11-23

### Fixed

- A long simulation no longer freezes the Model tab's window. The solver thread
  (pure Python) was starving the window's thread of the interpreter lock, so the
  window stopped repainting and a click brought up "Not responding". A run now
  asks the interpreter to switch threads every 0.5 ms instead of 5 ms, and puts
  the setting back when it ends.

### Changed

- **The model is locked while a simulation runs.** The canvas and the block
  inspector are read-only: no moving, wiring, deleting, pasting, quick insert,
  parameter dialogs or undo and redo, and the stop time, solver and step
  controls are greyed. A refused edit says why in the bottom bar. The lock lifts
  when the run ends, is stopped or fails. Console commands that change the
  model (`set_param`, `add_block`, `delete_block`, `add_line`, `delete_line`,
  `open_system`) and `sim` refuse with a message while a run is on. New, Open,
  an example, a recent file or quitting during a run asks whether to stop it.

## 0.30.1 - 2026-11-19

### Fixed

- 0.30.0 was tagged but not published: its macOS test run failed on a layout
  check of the Design tab's PID view. The Limits tuning section now sits above
  the tuning readout, so the readout is again the last thing before Reset. 0.30.1
  carries everything in 0.30.0.

## 0.30.0 - 2026-11-19

### Added

- **Limits tuning** in the Design tab's PID view. Tick the limits you need
  (overshoot, rise time, settling time with a 2 % or 5 % band, DC error, phase
  margin, gain margin), give each a value and press *Tune to limits*: an
  optimiser searches the gains of the chosen controller type and reports every
  limit as met or missed with the value it reached. When limits contradict each
  other or the plant, it shows the closest design instead of hiding the miss.
- The ticked limits are shaded on the Design tab's step plot: a block above the
  overshoot limit, two blocks outside the settling band from the settling time
  on, a block below 90 % after the rise-time limit, and two slim blocks at the
  far right for the DC error.

## 0.29.1 - 2026-11-19

### Added

- **Set K for peak of T** in the Design tab's Gain view: the same tuning as
  `mtune`, with a dB field (default 2.3). It sets the gain so the Nichols curve
  is tangent to that closed-loop M-contour.

## 0.29.0 - 2026-11-19

### Added

- `mtune(G, M)`: the proportional gain that makes the Nichols curve of `K*G`
  tangent to the closed-loop M dB contour, i.e. the peak of the complementary
  sensitivity is exactly M. `mtune(G, M, 'abs')` takes a linear magnitude.
  `C.tuning` holds the gain, the achieved peak and the frequency of tangency.

## 0.28.1 - 2026-11-19

The 0.28.0 release, published. 0.28.0 was tagged but never published: three
tests written for Windows failed on the macOS and Linux build machines (shortcut
text in the Mac's command-key form, and a minimum-height ceiling measured with
Windows fonts), so no installer was made. The app itself is unchanged;
everything in 0.28.0 below is in this release.

## 0.28.0 - 2026-11-19

A reworked window: a side panel on every workspace with Cedric always in it,
the three design apps folded into a Design tab and the analysis panes, one
search for every action, fewer menus, and blocks added from the keyboard.

### Added
- **A side panel on every workspace** (Ctrl+\), with Cedric as its last tab:
  Analyse has *Loop · Design · Cedric*, Model *Properties · Cedric*, Console
  *Workspace · History · Cedric*. Cedric keeps the conversation when you switch
  workspace, and reads the loop on Analyse and the model on Model.
- **The Design tab** (the *Design* button in the context bar): Gain,
  Compensator and PID. Changes apply to the loop at once, the panes follow, one
  drag is one undo step, and *Reset* goes back to the controller you started
  from. The PID page has its own Step, Bode or Nichols plot.
- **Compare** on every plot pane: show the loop's other systems, snapshots and
  systems handed to `ltiview` in the same pane.
- **Search** (Ctrl+K or Ctrl+Shift+P, or the field in the title strip): every
  menu action, pane kind, preset, block, example, help page and recent file,
  the current workspace's first.
- **Keyboard shortcuts** sheet (Help, Ctrl+/).
- **Preferences** (Edit, Ctrl+,): theme, title bar, classic block boxes,
  snapshot bar, autosave, update checks and where a scope opens.
- **Plant** button in the context bar: the preset plants and systems from the
  console workspace.
- **Add blocks from the keyboard:** double-click empty canvas, start typing on
  the canvas, or drop a wire on empty space to get a list of blocks that fit;
  a block added from a wire comes connected, in one undo step.
- **Scopes can dock** into the Model side panel and undock again.
- Selecting one block reopens a closed Properties panel; while it is closed a
  tab at the canvas edge brings it back.

### Changed
- **The Apps menu is gone.** The Control System Designer and PID Tuner are the
  Design tab; the LTI Viewer is the panes' Compare menus. `sisotool`,
  `pidtuner` and `ltiview` at the console open those.
- **Menus are File, Edit, View and Help.** Export is under File; the theme,
  title bar, block boxes, autosave and update checks are in Preferences; the
  presets are under *Plant*.
- **The loop editor is the Analyse side panel's Loop tab** (*Edit loop*), not a
  dock at the left edge.
- **The stability lamp and the margins (PM, GM, wc) are in the bottom bar** on
  Analyse; Console's bottom bar says whether something is running.
- **Moved shortcuts:** Export pane as PNG is Ctrl+Shift+E (was Ctrl+Shift+P);
  Ctrl+Shift+L, D and T are gone with the apps; Ctrl+B shows the block palette
  from the View menu.
- The shrimp at the foot of the rail opens Cedric; *Docs* under it opens the
  documentation (F1).
- The window's minimum size is smaller, so it fits small laptop screens with
  every panel open.

### Fixed
- The root locus pane could freeze for minutes on a tuned PID loop.
- Dragging in the designer now updates the plots during the drag, not only
  after it stops.
- Tests no longer read or clear your own window layout settings.

## 0.27.1 - 2026-11-18

The 0.27.0 release, published. 0.27.0 was tagged but never published: two
tests failed on the build machines, so no installer was made. Everything in
0.27.0 below is in this release.

### Fixed
- **`s(5) = 'e'` on a 3-character string** stopped with a Python error on
  newer numpy instead of padding with char 0.

## 0.27.0 - 2026-11-18

Undo for the loop, a File menu that follows the workspace, cleaner analysis
plots, and 32 console answers that now match MATLAB.

### Added
- **Undo for the loop.** A new Edit menu with Undo (Ctrl+Z) and Redo (Ctrl+Y or
  Ctrl+Shift+Z). On Analyse each change to the loop is one step: editing a
  block, applying a controller, loading a preset, restoring a snapshot,
  linearising, a console command that changes the loop, opening a loop or
  starting a new one. On Model the same keys undo the canvas, inside
  subsystems too. The bottom bar says what was undone.
- **Drop files on the window.** A model opens on Model, a script on Console.

### Changed
- **The File menu acts on the workspace in view.** New (Ctrl+N), Open (Ctrl+O),
  Save (Ctrl+S) and Save as (Ctrl+Shift+S) make, open or save the loop on
  Analyse, the model on Model, and the script on Console (a live script on the
  Live tab). File > New session is now File > New.
- **Analyse opens with four panes** (step, Bode, root locus, metrics) the first
  time and after Reset layout, and a saved layout is restored at launch.
- **One name for applying a design:** every such button says *Apply to loop*.
- **Examples open fitted** to the Model canvas.

### Fixed
- **Root locus of a plant whose branches lie on one vertical line** (the
  default plant) had an unreadable axis with ticks like `-1.0000000000000002`.
- **Legends** move to the emptiest corner of a pane, and a lone legend is
  hidden in a narrow pane.
- **Bode annotations** (peak, BW, wc) no longer overlap.
- **32 console results that were silently wrong**: char matrices such as `['ab'; 'cd']`, `x(2) = 7`
  after `x = 5`, `double("3.5")`, `sum` and `prod` of integers (a double, not
  saturated), `1/-0`, `rem(5,0)`, `size(1:0)`, reductions of empty matrices and
  over `[1 2]`, `eps(x)`, an empty for loop's variable, `num2str`, `int2str`,
  `mat2str`, `sprintf`, `strcmp`, `strcat`, `string`, `interp1` nearest ties,
  `pole` (a real column), `freqresp` (ny x nu x N) and `margin` at unit DC gain.

## 0.26.1 - 2026-11-12

Two fixes: model scripts stay out of the way, and plot axes read plainly.

### Fixed
- **A model's setup scripts keep you on the Model tab.** A script that drew a
  figure used to switch the window to the Console page; its figures now wait
  there while you stay on the model.
- **Plot axes only use a common factor for small or large numbers.** An axis
  reading 0.3 showed "300" with "×0.001"; a factor now appears only when the
  values are under 0.1 or over 1000. Axes with units (s, ms) are unchanged.

## 0.26.0 - 2026-11-12

Models can run their own setup scripts, and the Model tab gives the canvas
more room.

### Added
- **Model scripts.** A model can name `.m` files to run in the console's
  workspace when it opens, before every run, or both, as a Simulink model's
  PreLoadFcn and InitFcn do: set `Kp`, `Ts` or a plant's matrices in a script
  and the blocks read them. *Scripts…* on the Model tab lists them in run order
  (add, remove, move, tick, Run now); the list is saved in the `.evx`, with
  paths relative to the model file. A missing script is a warning when the model
  opens; before a run, a missing or failing script stops the run and the console
  names the script and line. A model opened from a file you did not save from
  Evans asks before running its scripts, with a *Trust this model* choice that
  is remembered. `set_param(model, 'PreLoadFcn' / 'InitFcn', 'setup; gains')`
  and `get_param` edit and read the same list, and `load_system` and `sim` run
  them. Older files open with no scripts.

### Changed
- **The Model tab's status line and file name sit in the window's bottom bar**,
  shown only on that page. The standing wiring hint under the canvas is gone,
  and the *Show global scope* toggle sits under the block inspector, so the
  canvas reaches the bottom of the window.

## 0.25.1 - 2026-11-12

Two console fixes.

### Fixed
- **`varargout` works.** `function varargout = f()` returns each element as
  its own output, after any named ones, and asking for more than were set
  gives MATLAB's "Output argument ... not assigned" error. The forwarding
  idiom `[varargout{1:nargout}] = g(...)` works, as does `[c{:}] = f()` in
  general, and an anonymous function passes the number of outputs on.
- **`true(n)` and `false(m, n)`** make logical arrays, as `zeros` and `ones`
  make numeric ones. Plain `true` and `false` are still scalars.

## 0.25.0 - 2026-11-11

A stability promise, and groundwork for 1.0.

### Added
- **A written stability promise.** The README and the home page have a
  Stability section: what 1.x keeps (model files, the console's
  MATLAB-compatible results, saved settings), what patch, minor and major
  releases may change, and what is not promised. It takes effect from 1.0.
- **Old model files are tested on every build.** `tests/fixtures/models/` holds
  the four examples as 0.12.1 shipped them (`.fmdl`, taken from git history)
  and a minimal file in the format used before 0.9. New tests load, compile and
  simulate each one, check the old examples simulate like the current `.evx`
  ones, round-trip every example through `.evx` and `.fmdl`, and check that a
  file from a newer format is refused.

### Changed
- **The Mac update check reads the `.dmg`.** Evans on a Mac now looks for the
  disk image in a release, not the Windows installer, so a release without a
  Windows build still reaches Macs, and the prompt links straight to the
  download.

### Internal
- A startup-time test (cold window build against a budget) and size budgets for
  the Windows folder, the installer and the Mac disk image, checked in CI.

## 0.24.0 - 2026-11-11

Fast loops over arrays.

### Changed
- **Writing into a numeric array no longer copies it.** `a(k) = v`, `A(i,j) = v`,
  `A(:,k) = col` and `A(i,j,k) = v` change the array in place when no other
  variable, container, function or view holds it, so filling a pre-allocated
  array in a loop takes time in proportion to its length: 10⁵ writes went from
  about 16.5 s to 1.9 s. The array is still copied whenever MATLAB's value
  semantics need it (`b = a`, `c = {a}`, `s.f = a`, function arguments,
  anonymous-function captures, `ans`, `for v = a`, maps, tables, object
  properties, and views such as `a(:)`, `a'` and `reshape(a, …)`). Growing past
  the end, deleting with `= []` and a change of class still make a new array.

## 0.23.0 - 2026-11-11

A window for every Scope.

### Added
- **A Scope block opens in its own window.** Double-click a Scope block on the
  Model tab and its signals, and only those, are plotted in a window of their
  own, titled after the block and the model. Several can be open side by side;
  each redraws when a run finishes, and double-clicking the block again brings
  its window forward. Copy (Ctrl+C), Export… and "Compare with earlier runs"
  work there as in the scope below the canvas. The windows close when another
  model is opened. A Scope block's parameters are in the inspector.

### Changed
- **The scope below the canvas is now the global scope**, with every logged
  signal, and is folded away behind a **Show global scope** button. Whether it
  is open is remembered.

## 0.22.0 - 2026-11-11

Blocks that look like what they do.

### Added
- **Blocks on the Model tab look like what they are.** Gain is a triangle
  pointing along the signal, Sum a circle with its signs at the ports, Product a
  circle with × or ÷, Integrator a rounded box with 1/s. Saturation and Switch
  show their characteristic, Step, Ramp and Sine their waveform. Mux and Demux
  are a narrow bar, Goto and From flags, Inport and Outport pills, and a
  Subsystem has its name on a plate across the top. Ports stay where they were,
  so wiring and existing models are unchanged; rotate, flip, selection and the
  diagram exports all follow the shape. **View ▸ Classic block boxes** brings
  back the plain rectangles and is remembered.

## 0.21.0 - 2026-11-11

No more lost work on quit, and a new licence.

### Changed
- **Evans is now licensed under the GNU GPL, version 3 or later** (it was MIT).
  You can still use, share, change and sell it; anything distributed that is
  built on Evans must stay open under the same licence. Releases up to 0.20.0
  remain available under MIT. Cedric stays all rights reserved.
- **Evans asks before quitting or replacing an unsaved model or live script.**
  The Model tab and the Live editor now show an unsaved mark (the live script's
  file name; a file label at the Model tab's bottom right). Quit settles script
  tabs, the live script and the model in turn with Save / Discard / Cancel; a
  Save whose file dialog is cancelled counts as Cancel. Open, Open Recent,
  File > Examples and double-clicking a workspace model ask before replacing
  unsaved content. Running cells or a simulation does not count as a change.

## 0.20.0 - 2026-11-11

A new model file, and a crash fixed.

### Changed
- **Models are saved as `.evx`.** New models get the new extension. Your `.fmdl`
  files keep opening as before. The first time you press Save on one, Evans asks
  once whether to save it in the new format; if you say yes it writes `name.evx`
  beside it and never touches the original. Save As offers both types, so you
  can still save a `.fmdl` for someone on an older Evans.
- **Older versions of Evans cannot open `.evx` files.** If you share a model
  with someone who has not updated yet, use Save As > `.fmdl`.
- **The Model tab remembers its file.** Save writes to the file the model came
  from, and Save As asks where. A model is written to a temporary file first and
  swapped in, so a failed save leaves the old file whole.
- Opening a model by name (`open_system`, `sim`, recent files) looks for `.evx`
  first, then `.fmdl`. Double-clicking either type opens Evans.

### Fixed
- **A crash after closing a 3-D figure.** Closing or redrawing a 3-D plot or pie
  right after clicking a data tip, turning it or switching theme could make
  Evans close without warning a little later. A redraw meant for a figure that
  is gone is now skipped.

## 0.19.0 - 2026-11-10

Your unsaved work survives a crash.

### Added
- **Autosave for crash recovery.** Every minute, Evans keeps a copy of any script
  tab, live script or model diagram with unsaved changes, in its own folder,
  never over your files. If Evans closes without being asked to, the next start
  offers them back: Restore, Discard, or ask next time. Restored documents come
  back unsaved, so nothing is written to your files until you save. The last few
  versions of the model are kept.
- **File > Autosave for crash recovery** turns it off, or sets it to every 30
  seconds, 1, 2 or 5 minutes.

### Known issues
- Quitting does not yet ask about an unsaved model or live script, only about
  script tabs. Save them before you quit.

## 0.18.0 - 2026-11-09

Editing and plotting polish.

### Added
- **Expand Subsystem.** Right-click a subsystem on the canvas to put its blocks
  back in the parent diagram, the inverse of Create Subsystem. One undo step.
  Subsystems with an enable, trigger or action port are refused.
- **Blocks snap by port.** While you drag a block, its ports line up with the
  ports they are wired to, with a guide through the pair. Hold Alt to turn it off.
- **Copy and export from the scope.** Ctrl+C or the right-click menu copies the
  plot as an image and the visible data as tab-separated text. Export now writes
  PNG, SVG, PDF and EPS, with a chosen size, resolution and theme.
- **Data tips on 3-D axes.** Click a point on a 3-D plot to pin its X, Y and Z,
  and click the tip to remove it.
- **Eleven help pages** for plotting commands that had none: `histogram`, `stem`,
  `stairs`, `semilogy`, `loglog`, `saveas`, `print`, `sgtitle`, `close`, `clf`
  and `gcf`.

### Changed
- **Figures have numbers.** `figure(n)` goes back to figure `n` (or opens it),
  `gcf` follows the tab you select, and `clf` empties the current figure in place.
- **`close` with no argument closes the current figure,** as in MATLAB. It used
  to close all of them; `close all` still does.
- **Switching theme no longer redraws a 3-D figure.** The view angle, pinned tips
  and colour map stay as they were.

## 0.17.2 - 2026-11-09

The first installable release of the 0.17 series. Versions 0.17.0 and 0.17.1
were tagged but never published: the build stops when any platform's tests
fail, and one Mac-only test did. Everything in those two entries is in this
release.

### Fixed
- **The Mac test suite passes again.** A check on the title of a message box
  assumed a title bar, which Mac alerts do not have. It was the test that was
  wrong, not the dialogs.

## 0.17.1 - 2026-11-09

A wording fix for Mac users. Tagged, never published (see 0.17.2).

### Fixed
- **The Mac update prompt says what to do.** It used to say the copy "runs from
  source". It now says the Mac app cannot update itself yet, and to download the
  new disk image from the release page and drag Evans to Applications.

## 0.17.0 - 2026-11-09

The rest of the language work for running other people's MATLAB code: real
types, tables, classes, more than two dimensions, and errors that point at the
right line. Tagged, never published (see 0.17.2).

### Added
- **Integer and single types.** `int8` to `uint64` and `single`, with saturation
  and MATLAB's mixing rules, plus `cast`, `intmax`, `intmin`, `idivide`, the
  `bit*` functions and `zeros(..., 'int8')`.
- **String arrays.** `"abc"` is a string, separate from `'abc'`: `numel("abc")`
  is 1, `+` joins, and `strlength`, `string` and `isstring` exist.
- **N-D arrays.** `zeros(2,2,2)`, indexing with any number of subscripts, `cat`,
  `permute`, `squeeze`, `reshape`, `repmat`, `meshgrid` and `ndgrid` in 3-D,
  reductions along a dimension, and display as `ans(:,:,k)` pages.
- **Tables, dates and times.** `table` with brace indexing, assignment,
  `sortrows`, `join`, `groupsummary` and more; `datetime`, `duration`,
  `timetable`, and `fitlm` with its summary.
- **`classdef`.** Value and handle classes, properties with attributes, `get.`
  and `set.` methods, inheritance, operator overloading, events and enumerations.
- **Sparse matrices and iterative solvers** (`sparse`, `pcg`, `gmres`, `eigs`),
  **MAT-files in v7.3 format**, saving live scripts back to `.mlx`, and the
  dialog functions (`uigetfile`, `inputdlg`, `questdlg`, `waitbar`, `ginput`,
  `input`).
- **`inputParser`** and **nested functions** that share their parent's variables.

### Changed
- **Errors in your own functions read like MATLAB's.** `Error using f (line 2)`,
  then `Error in g (line 5)` with the source line, for every caller down to the
  script. Too many or too few arguments say so. A script named with dots, such
  as `C.3.2.m`, explains why it cannot be called by name.

### Known issues
- Not yet: arrays of objects, `subsref` overloading, time zones, categorical
  arrays and datetime axes in plots.

## 0.16.2 - 2026-11-09

A crash fix in the Model tab, and signal names that carry through to the scope.

### Added
- **A named signal is its name in the scope.** Name a wire and the scope's
  legend, channel list, cursor readout and XY labels show that name instead of
  `G.out`. Names set inside a subsystem, or on its output, are kept when the
  model is flattened for a run.

### Fixed
- **Selecting a wire no longer crashes the app.** Clicking the movable middle
  part of a wire and releasing without dragging raised an error inside the
  canvas, which closed Evans. The click now just selects the wire, and Delete
  removes it.

## 0.16.1 - 2026-11-09

Functions that pass their extra arguments on, such as the `ore` helper from a
signal-processing lab, now run.

### Fixed
- **`c{:}` and `varargin{:}` expand into separate arguments.** `f(a, b,
  varargin{:})`, `f(c{:})`, `[c{:}]` and `{c{:}, 4}` now pass or join each
  element, and an empty cell adds nothing. Before, the whole list arrived as one
  value and the call failed with a Python `TypeError`.
- **`@(varargin)` and `@(k, varargin)` accept any number of arguments.**
- **Huge matrices no longer freeze the window.** A matrix with more than 10 rows
  or 100 columns prints its corners and a size line, and a live script's output
  box stops at 500 lines. A stereo `audioread` without a semicolon used to print
  over a million rows.

### Known issues
- Errors from your own functions still show Python wording and no function
  name (fixed in 0.17.0).

## 0.16.0 - 2026-11-09

The first part of running other people's MATLAB code: scripts that build code
from text, keep lookup tables, or name a function Evans does not have.

### Added
- **A clear error for MATLAB functions Evans lacks.** Typing `accumarray` or
  `histcounts` now says it is a MATLAB function Evans does not have yet, so
  nobody hunts for a typo. The new *Not in Evans* help page lists them.
- **`eval`, `evalin('base', ...)`, `feval`, `str2func`, `func2str` and
  `nargin(fn)`.** `func2str` returns an anonymous function as MATLAB prints it.
  `eval` inside a function can read its variables but stops with an error
  rather than silently lose an assignment.
- **`containers.Map`.** Text or numeric keys, `m(key) = value`, `keys`,
  `values`, `isKey`, `remove`, `Count` and the `m.keys()` method form. A map is
  a handle, so two names for it share one table.
- **`validateattributes`, `magic` and `fileread`.** `magic` gives MATLAB's own
  squares. The operators are also functions now, so `@plus` and
  `feval('minus', a, b)` work.

### Fixed
- **A function handle held in a variable can be passed as an argument at the
  prompt.** `cellfun(h, a, b)` used to call `h` with no inputs when `h` had been
  made on an earlier line.
- **A handle shows as MATLAB writes it,** `@(x,y)x.^2+y`, instead of a Python
  function address.

### Known issues
- Not yet: `inputParser`, nested functions, integer types, string arrays,
  `table` sorting and joining, N-D arrays, `classdef`, `sparse` and the dialog
  functions (all added by 0.17.0).

## 0.15.1 - 2026-11-04

Two layout fixes in the analysis panes.

### Fixed
- **Frequency analysis no longer scrolls as a page.** Only its control column
  scrolls now, so the Bode, Nyquist and Nichols plots fill the pane instead of
  growing to fit the controls.
- **Pane dropdowns fit their text.** The view and system pickers in a pane
  header are as wide as the name they show, instead of clipping long names with
  room to spare beside them.

## 0.15.0 - 2026-11-04

The console draws the closed-loop grids of the frequency charts, the Nichols
chart's gain contours are drawn right, and the analysis panes warn you off views
that do not mean anything for the system you picked.

### Added
- **M-circles and the Nichols grid in the console.** `grid on` after `nyquist`
  draws the M-circles of constant closed-loop gain, labelled in dB; after
  `nichols`, or with the new `ngrid`, it draws the Nichols chart's closed-loop
  gain and phase contours. `ngrid('new')` starts held axes for the plot that
  follows, and `nyquistoptions`' `Grid` is honoured.
- **Warnings in the analysis panes.** The system picker marks the combinations
  that make no practical sense, such as a Nyquist plot or root locus of the
  closed loop T, or the step response of the open loop L. They still draw; the
  tooltip says why the result means nothing.
- **More room for the panes.** The pane count buttons sit at the right of the
  top pane's header instead of on a row of their own, and Settings > Show
  snapshot bar hides the snapshot row.

### Fixed
- The Nichols chart's gain contours above 0 dB were drawn as open arcs, only
  their upper half. They are the closed loops round the critical point they
  should be, on the Frequency tab as well as in the console.

## 0.14.0 - 2026-11-03

Figures go well beyond lines and bars: 3-D surfaces you turn with the mouse,
images and colour maps, scatter, error bars, pies, contours, tiled layouts and a
second y axis. Hover reads a figure out, a click pins a data tip, and figures
save as PDF and EPS for papers. Two changes alter how existing scripts look;
they are listed first.

### Changed
- **Line colours are honoured.** `plot(x, y, 'r--o')` draws a red line, and
  `'Color'`, `'LineWidth'`, `'MarkerSize'` and `'DisplayName'` take effect.
  Before, the colour letter was ignored for the theme's colours, which are still
  used when a script gives none. Line specs can also be written in any order,
  `'o-r'` as well as `'r-o'`.
- **The prompt keeps the last figure, as MATLAB does.** A `title`, `legend`,
  `xlabel` or `hold on` typed on a later line reaches the figure drawn last,
  which is redrawn in its tab. Before, it had to be on the plot's own line. Once
  you close the figure, the next plot starts afresh.

### Added
- **More kinds of plot.** `scatter`, `errorbar`, `area`, `fill`, `patch`, `pie`,
  `quiver`, `contour` and `contourf`; stacked bars with `bar(..., 'stacked')`,
  and `barh` now really draws its bars sideways.
- **3-D axes.** `plot3`, `scatter3`, `surf`, `mesh` and `quiver3`, with `view`,
  `zlabel`, `zlim` and `shading`. Drag to turn the axes, right-drag to zoom.
- **Images and colour.** `imagesc`, `image` and `imshow`, with `colormap`
  (`jet`, `turbo`, `hot`, `gray` and the rest), `colorbar` and `caxis`. `parula`
  is MathWorks' own map, so Evans shows viridis, the open map closest to it.
- **Layouts and annotation.** `tiledlayout` and `nexttile`, a second y axis with
  `yyaxis`, `text`, `xline`, `yline`, `annotation` and `colororder`. An axes from
  `nexttile`, `subplot` or `gca` can be passed first to `plot`, `title` and the
  rest.
- **Reading a figure.** Hover over a curve, a marker, a contour line or an image
  for its values; click to pin a data tip there, and click the tip to remove it.
- **PDF and EPS.** `exportgraphics`, `saveas`, `print` and the figure's Save
  write PDF and EPS drawn for print, dark on white, as well as PNG, JPEG, TIFF
  and SVG. `'Resolution'` and `print -r300` set a picture's resolution.
- **36 new help pages**, one for each of these commands and for `bar`.

### Known issues
- Plot handles: `h = plot(...)` followed by `set(h, ...)` or `h.Color = ...`.
  Give the properties as name-value pairs in the plot call instead.
- Colour (m-by-n-by-3) images and `imread`, which need N-D arrays (N-D arrays
  arrived in 0.17.0).

## 0.13.0 - 2026-11-03

Every known bug from 0.12 is fixed, Excel workbooks open at the console, and
every console command has a help page. Two of the fixes change what existing
models compute; they are listed first.

### Changed
- **A Unit Delay is one sample late, as in Simulink.** Fed by a continuous
  signal, it showed the sample it had just taken, so it acted as a zero-order
  hold. It now shows the sample before, from any kind of signal.
- **Discrete blocks in a chain add no extra delay.** When several discrete
  blocks act at the same instant, each now sees the new output of the ones
  feeding it, as Simulink orders them. A Zero-Order Hold feeding a Discrete
  Transfer Fcn, or a Discrete-Time Integrator, used to hand over the sample
  before. A discrete loop with no delay in it, which Simulink refuses, now runs
  with a warning.

### Added
- **Excel workbooks.** `readmatrix`, `readtable`, `writematrix` and `writetable`
  read and write `.xlsx` files, with the `'Sheet'` and `'Range'` options.
  `xlsread`, `xlswrite` and `sheetnames` are new. The old `.xls` format is not
  supported; save it as `.xlsx`.
- **A help page for every console command.** The 93 functions that had none,
  from `fread` and `designfilt` to `gamma` and `datenum`, now have one with a
  runnable example. The special functions have a group of their own in the index.
- **`designfilt` filters work everywhere.** `filter(d, x)`, `freqz(d)`,
  `impz(d)` and `grpdelay(d)` take a designed filter, as `filtfilt` already did.

### Fixed
- **A PID block with *Limit output* stalled the run** once its output reached the
  limit and the integrator had to ride it. It now finishes in about a second,
  and the output never passes the limit.
- **A fixed-step run (`ode1` to `ode5`) stopped one output step short** of the
  stop time. It now logs the last instant.
- **An anonymous function read its variables when it was called, not when it was
  made.** After `k = 2; f = @(x) k*x; k = 10;`, `f(1)` gave 10; it gives 2, as
  in MATLAB.
- **Growing a cell or struct in a loop was slow.** `c{end+1} = k` copied the
  whole cell each time, so 10,000 of them took 3.5 seconds. A cell or struct no
  other variable holds is now written in place, so the same loop takes under a
  tenth of a second.

## 0.12.1 - 2026-10-30

The first download of everything listed under 0.12.0, which was tagged but never
built: its tests failed on newer libraries, so no installer was made.

### Fixed
- `logm` and `sqrtm` stopped with an error under SciPy 1.18 and later. They work
  with old and new SciPy alike.

## 0.12.0 - 2026-10-30 (not released, see 0.12.1)

The Model tab and the console now work together the way Simulink and MATLAB do,
the block library has most of what everyday models use, and the console gained
the functions logged data needs.

### Added on the Model tab
- **Parameters from the workspace.** Any numeric block parameter takes a MATLAB
  expression: a Gain of `Kp`, a frequency of `2*pi*f`, a denominator of
  `[1 2 1]`. It is evaluated in the console's workspace each time the model
  runs, so changing `Kp` at the prompt and pressing Run uses the new value. A
  missing variable stops the run with the block, the parameter and the text that
  failed.
- **Simulink commands at the console.** `sim('model')` runs a model by name, from
  the canvas or from `model.fmdl`, and returns `out.tout`, `out.yout` (from
  top-level Outports) and one field per To Workspace block. `new_system`,
  `load_system`, `open_system`, `save_system`, `get_param`, `set_param`,
  `add_block`, `add_line`, `delete_block` and `find_system` build and change
  models from a script, with Simulink's names for blocks and parameters. A loop
  that sets `Kp` and calls `sim` is a parameter sweep.
- **Runs reach the workspace.** Pressing Run leaves the output in the console as
  `out`. To Workspace saves as a timeseries, a structure with time, or an array;
  From Workspace reads `[t, u]` or either structure. Stop time, solver and step
  are saved with the model.
- **MATLAB code in a block.** The Fcn block applies an expression such as
  `u(1)*sin(u(2))`; the MATLAB Function block runs a whole function, its
  arguments and outputs becoming its ports.
- **Conditional subsystems.** An Enable, Trigger or Action Port block inside a
  subsystem makes it run only while enabled, once per trigger edge, or when an
  If or Switch Case block picks it. States are held or reset, outputs held or
  reset while it does not run. The Integrator has a reset port.
- **Twenty-nine new blocks in all.** Besides those above: Relational and Logical
  Operator, Compare To Constant and To Zero, Bitwise Operator, Memory,
  Discrete-Time Integrator, Discrete FIR and Filter, Counter, Repeating
  Sequence, Signal Builder, 2-D Lookup Table, Prelookup, XY Graph, Goto/From,
  and Data Store Memory, Read and Write.
- **Editing.** From the right-click menu: rotate and flip a block, add a text
  note, name a signal on its wire, drag a wire's bend, and Create Subsystem from
  Selection. Each is one step of undo.
- **Export and compare.** The diagram exports as SVG, PDF or PNG, or prints; the
  scope's signals export as CSV or `.mat`. The scope keeps the last five runs and
  can draw them under the new one, and an XY Graph gets its own view.
- **Examples.** File > Examples opens a DC motor speed loop, cruise control, an
  inverted pendulum, and a PID with a saturating actuator (windup and
  anti-windup side by side).

### Added at the console
- **Data files.** `readmatrix`, `readtable`, `writematrix`, `writetable` and the
  older `csvread` and `dlmread`, with a header row skipped; `fopen`, `fprintf`
  to a file, `fgetl`, `fscanf`, `textscan`; `jsondecode` and `jsonencode`; a
  small `table`.
- **Statistics and linear algebra.** `var`, `cov`, `corrcoef`, `prctile`,
  `movmean`, `smoothdata`, `detrend`, `normcdf`, `ttest`, `regress`; `svd`,
  `qr`, `lu`, `chol`, `pinv`, `expm` and the rest; `randi`, `randperm`, `rng`.
- **Text, cells and structs.** `strsplit`, `strjoin`, `regexp`, `regexprep`,
  `contains` and their kin; `cellfun`, `arrayfun`, `cell2mat`, `struct2cell`,
  `isequal`, `ismember` on text.
- **Signals, fitting and optimisation.** `filtfilt`, `fir1`, `designfilt`,
  `pwelch`, `spectrogram`, `resample`, `xcorr` and the windows; `lsqcurvefit`,
  `fsolve`, `fmincon`, `linprog`, `integral`, `spline` and `fit`.
- **The system.** `who`, `whos`, `dir`, `exist`, `system`, dates (`datestr`,
  `datenum`), and number functions from `nchoosek` to `dec2bin`.

### Fixed
- **Answers that were silently wrong.** `{1,'a';2,'b'}` is 2x2, not 1x4;
  `struct('a',{1,2})` is a 1x2 struct array; `error('my:id', ...)` keeps its
  identifier; `persistent` and `global` work; and copying a cell or struct no
  longer shares it, so changing the copy leaves the original alone.

## 0.11.0 - 2026-10-27

### Added
- **Symbolic maths.** `syms s t` makes symbolic variables, and from then on
  formulas stay exact and print the way MATLAB prints them. `laplace` and
  `ilaplace` transform both ways, `simplify`, `expand`, `factor`, `partfrac` and
  `subs` work on formulas, and `diff`, `int`, `limit`, `taylor` and `solve` do
  the calculus and the equations. Symbolic matrices work too, so
  `C*inv(s*eye(2) - A)*B` gives a transfer function by hand. `numden` and
  `sym2poly` turn a formula into a `tf`, `double` and `matlabFunction` turn it
  into numbers, and `fplot` draws it. Each has a help page.

### Fixed
- A Model-tab simulation without discrete blocks showed its progress bar at 0 %
  until the run was over, and Stop waited for the end. Both now work while it
  runs.

### Known issues
- Symbolic functions such as `syms y(t)`, and so `dsolve`, are not supported yet.

## 0.10.1 - 2026-10-23

Commands that printed a wrong number without any warning now give MATLAB's
answer, or stop with an error that says why.

### Fixed
- **Discrete models.** `damp` maps each pole to the s-plane before giving its
  damping and frequency, `dcgain` is the gain at `z = 1`, `errconst` takes its
  limits there too, `freqresp` evaluates on the unit circle, and `bode` stops at
  the Nyquist frequency.
- **Building models.** `ss(A, B, C, D, Ts)` keeps the matrices as the discrete
  ones, as MATLAB does, instead of discretising them again. `zpk(z, p, k, Ts)`
  is discrete. `tf(..., 'InputDelay', T)` no longer builds a discrete model with
  sample time `T`; Evans has no exact delays yet, so it stops and suggests
  `pade`.
- **Analysis.** `routh` handles a row of zeros and reports roots on the
  imaginary axis as marginal, not stable. `stepinfo` of an unstable system gives
  `NaN`, with `Peak` and `PeakTime` `Inf`. The delay margin is right for a
  negative phase margin. `dcgain` gives the whole matrix for several inputs and
  outputs, and cancels the common factor in `s*H`. `rlocus(G, k)` uses the gains
  in `k`, and `sisotool(G, C)` opens on the compensator `C`.
- **Arrays.** `sum`, `mean`, `cumsum`, `max`, `min` and the rest return MATLAB's
  shape along a dimension: `sum(A, 2)` is a column, `sum([1 2 3], 1)` the row
  itself. `sort(A, 2)` sorts rows, and complex values sort by magnitude.
  `logspace(a, pi)` ends at pi. `clear K*` and `clear -regexp` remove what they
  match. `zeros(2, 3, 4)` and `repmat('ab', 2, 1)` stop with an error instead of
  a smaller answer: N-D arrays and multi-row text are not supported yet.

## 0.10.0 - 2026-10-22

### Added
- **Help inside Evans.** F1, Help > Documentation and Cedric on the rail open a
  help window of its own instead of the website: a page for every console
  command and the MATLAB basics scripts use, each with the ways it is called,
  what it does, an example you can run in the console with one click, and links
  to related pages. The index on the left is searchable.
- **Several scripts at once.** The Script tab holds each script in a tab of its
  own, Untitled until it is first saved. A dot marks a tab with unsaved changes,
  and closing it or quitting Evans asks whether to save first. The tabs that
  were open come back the next time Evans starts, each at the line you left it
  on. Ctrl+N, Ctrl+O, Ctrl+S, Ctrl+Shift+S and Ctrl+W act on scripts while a
  script has the keyboard.
- **Hover for syntax, Ctrl+click to go.** Resting the mouse on a function name
  shows how it is called; for one you wrote, its `function` line and the comment
  under it. Holding Ctrl underlines a name that leads somewhere, and Ctrl+click
  goes there: a local function's line, a `.m` file in a new tab, a built-in's
  help page. It works in scripts, live scripts, the console prompt and its output.
- **The debugger follows into function files.** Breakpoints work in any open tab.
  A run pauses inside a function file, Step in opens the file's tab, Stop works
  inside one, and a pause shows the Script tab at the paused line.
- **Cedric answers questions.** A side panel asks a free AI model on OpenRouter
  about the code at hand: the selection or the current `%%` section, the names
  and sizes of your variables (never their values) and the last error. He can
  propose an edit, shown as a change you apply or ignore, or a console command,
  which runs only when you click Run. Select some code or an error and an *Ask
  Cedric* button offers to explain or fix it. He needs a free OpenRouter key in
  the `OPENROUTER_API_KEY` environment variable; Evans never saves it.

### Fixed
- `step` on a state-space model, `lsim` without an initial state, and
  `poly(roots(p))` no longer fail.
- Before a run, open `.m` files with unsaved changes are offered for saving,
  since the run calls them from disk.

## 0.9.8 - 2026-10-21

### Added
- **A Mac app.** `Evans-0.9.8-macos-arm64.dmg` is on the release, for Macs with
  Apple Silicon on macOS 13 or newer: open it and drag Evans onto Applications.
  It is not notarised by Apple yet, so the first launch needs *Open Anyway* in
  System Settings > Privacy & Security. An Intel Mac or an older macOS can still
  run Evans from source.
- On a Mac, `.fmdl` models open in Evans from Finder, tooltips show shortcuts
  the Mac way, Control-C stops the console as it does in MATLAB, Control-` opens
  the command window, TeX from MacTeX or Homebrew is found for PDF export even
  when Evans is opened from Finder, and `sound()` plays.
- The Mac app checks for a newer release once a day and offers the download
  page. It cannot update itself yet.

### Changed
- **The lessons are gone**: the Lessons menu, the lesson panel and the lessons
  page on the site. The self-test still checks the same closed-form results
  (exact margins, the critical gain of 8 at w = sqrt(3), second-order overshoot,
  the waterbed integral), now directly.
- A release is published only once both the Windows and the Mac build have
  passed their own self-test.
- Cedric, the shrimp on the splash and the rail, is not under the MIT licence:
  he is all rights reserved (`LICENSE-CEDRIC`). The code stays MIT. Both
  licences now ship inside the build.

## 0.9.7 - 2026-10-21

0.9.6 was tagged but never published: the new macOS test run stopped it. This
release carries everything listed under 0.9.6, plus the two fixes below.

### Fixed
- On macOS, settings saved under the old FauxMatlab name were never carried
  over, because the check for an empty settings store also saw the system-wide
  preferences.
- On macOS, a double pole such as `(s+1)^2` was sketched in the Bode asymptotes
  as two -20 dB/decade corners a hair apart, with a sliver of a phase ramp
  between them, instead of one -40 dB/decade corner. Corners within a relative
  1e-4 of each other are now one corner on every system.

### Changed
- The tests now run on macOS as well as Windows and Ubuntu. There is still no
  Mac installer; on a Mac, Evans runs from source.

## 0.9.6 - 2026-10-21

Tagged, never published (see 0.9.7).

### Added
- **The console speaks MATLAB.** Lines typed at the prompt go through the Script
  tab's translator, so `sys = tf(K, [T 1])`, `s^2` and `x(end)` work as written.
  A `for`, `if` or `while` stays open until its `end` (Escape drops it), and a
  bare variable echoes as `x = 5`. Python still runs: a line with `import`,
  `def`, `**` or `x[0]` goes to Python as before.
- MATLAB is the default elsewhere too: Auto in the Script tab picks MATLAB for a
  script that reads as both, console completion offers MATLAB's keywords.
- **Simulink's solver names.** The model toolbar offers `ode45`, `ode23`,
  `ode15s`, `ode23s`, `ode23t` and `ode113`, mapped to the closest method Evans
  has, and the fixed-step `ode1` to `ode5`. `ode2`, `ode3` and `ode5` are new.
  The scipy names (RK45, BDF, ...) are still there.
- **Any number of algebraic loops.** A model with several loops, or two loops
  sharing a block, is solved loop by loop, upstream first. The warning names
  every loop, and a loop that does not converge is named on its own.
- **Discontinuities are handled as Simulink does.** Saturation, dead zone,
  relay, switch, backlash, Coulomb friction, abs, sign and min/max hold their
  mode between switches; the solver stops exactly at each switch and restarts
  from there. A model that switches back and forth endlessly (a relay on an
  integrator, friction at rest) now finishes with a warning instead of hanging.
  Fixed-step solvers update the modes after every step.

### Fixed
- A relay with hysteresis switched off at its on-point: its memory never updated.
- Between two discrete sample times, the continuous state was carried over from
  the last plotted point instead of the true end of the interval, so an
  integrator could lose part of its value when the sample time did not line up
  with the plot grid.
- The last instant of a continuous run was never logged.
- An unknown solver name now gives a clear error, instead of failing late or
  being silently accepted by a model with no continuous states.

### Changed
- The default solver is shown as `ode45`; it is the same method as the old RK45
  default. With discontinuities in the model and no maximum step set, the step
  is capped at one fiftieth of the run, Simulink's default, so a short excursion
  cannot be stepped over.

## 0.9.5 - 2026-10-21

### Added
- **A splash screen while Evans starts.** The name, the version and Cedric
  appear as soon as Evans is launched, with a line saying what is loading and a
  bar for how far it has got, instead of nothing for several seconds.
- The first release delivered by the automatic updater: if you have 0.9.4, Evans
  offers this one by itself.

## 0.9.4 - 2026-10-21

### Added
- **Automatic updates.** Once a day, a few seconds after launch, Evans checks
  GitHub for a newer release and offers Update now, Update when I close Evans,
  or Later. The installer is checked against its published SHA-256 before it
  runs. Help > Check for updates asks on demand, and the same menu turns the
  daily check off. This is the last version you need to install by hand.
- **Completion everywhere you type code or LaTeX.** One popup in the console
  prompt, the Script editor and both kinds of live-script cell. It opens as you
  type and narrows as you go; Up and Down pick, Tab or Enter accept, Escape
  closes, Ctrl+Space opens it on demand. Each row shows the call form
  (`step(sys, t)`, `lqr(A, B, Q, R)`) and a one-line description.
- Candidates come from your workspace variables and their attributes, the
  console's commands, the MATLAB runtime's built-ins, Python keywords and the
  `.m` files in the folder.
- In LaTeX text cells it completes commands after a backslash, closes
  `\begin{...}` with its `\end`, and offers your figure labels after `\ref{` and
  `\eqref{`.
- Accepting a function inserts its brackets with the cursor between them, or
  after them if it takes no arguments.
- **Cedric**, the shrimp at the foot of the workspace rail, opens this
  documentation when clicked. So does Help > Documentation (F1).

### Fixed
- Save on the Live tab did nothing. It now saves back to the file the script
  came from, in that file's format, so an `.mlx` stays an `.mlx`. A new script
  goes to Save as, which offers `.mlx` and `.m`, and warns before an `.mlx`
  would drop figure captions, labels or the report template.
- The demo model drew loops between neighbouring blocks because they sat too
  close together. Forward wires now go straight, and the demo blocks are spaced
  out.
- Folding the block palette left a thin strip behind with a second Blocks
  button. It now folds away completely.

## 0.9.3 - 2026-10-20

### Added
- **PDF preview for live scripts.** Preview (Ctrl+Alt+P, next to Export) splits
  the Live tab: the script on the left, its PDF on the right. It rebuilds in the
  background when you run; the last good PDF and your scroll position stay put,
  and a failed build shows TeX's error line.
- **Report templates.** Page, font, title page, header and footer, numbering,
  whether code and output are shown, and extra preamble, taken from the script,
  your settings or the default. The preview and Export report both use it.
- Every figure in a report is a proper figure with a caption and a label you can
  `\ref`. Text cells are LaTeX in the report, and the Markdown marks and
  `{{expr}}` placeholders still work.

### Fixed
- `sound()` and `soundsc()` play in the Windows build. They used to say no audio
  output was available.

## 0.9.2 - 2026-10-20

### Changed
- The Model toolbar puts Open and Save first, so they never disappear when the
  window is narrow. Fit, Align and Space moved to a small panel in the canvas's
  corner, and hidden entries sit behind a labelled **More** button.
- The Edit-model panel always shows the whole loop, fitted; it no longer zooms,
  pans or scrolls.
- On the site, the Download button downloads the installer on Windows and points
  to running from source on macOS and Linux.

### Fixed
- Wiring on the Model canvas works again, by clicking port then port or by
  dragging. The preview wire was catching the second click.
- Right-click on a wire or block selects it first, so Delete wire and Delete
  block act on the thing under the cursor.
- Changing the theme could leave the window not responding. A theme change now
  asks to restart Evans, and applies on the next start.
- Right-clicking the empty title bar opens the Windows system menu again.

## 0.9.1 - 2026-10-20

### Added
- **A Windows installer** beside the portable zip. It installs for your account
  only, needs no administrator rights, adds a Start-menu shortcut and an
  uninstaller, and opens `.fmdl` models on double-click.
- **One title bar on Windows**, with the menus, the window title and the window
  buttons in it. Snap, edge resizing and Snap Layouts work as usual. View >
  Integrated title bar turns it off.
- **The documentation site**, with the command and block pages generated from
  the code so they cannot drift from it.
- Evans opens files given on the command line: models on the Model canvas,
  scripts in the Console.
- The taskbar shows Evans's own icon, even when run from source.

### Fixed
- `bandwidth(sys)` measured a closed loop around `sys` rather than `sys` itself.
  It now matches MATLAB, including the optional dB drop.
- A maximised window leaves a 2-pixel gap at an auto-hiding taskbar, so the
  taskbar can still be revealed.
- Windows 10 lost the top edge of the window frame; the title bar draws it now.
- The window title no longer repeats itself.

## 0.9.0 - 2026-10-20

First public release, and the first under the name Evans, after Walter R. Evans,
who invented the root locus. Before this it was a private project called
FauxMatlab; models and settings saved under that name still open.

### Added
- **The Holding Point icon set** on the workspace rail, the Model toolbar, the
  run controls, the figure controls and the pane picker, drawn in the current
  theme.
- Middle-button drag pans the Model canvas, as in Simulink.
- MIT licence, and a quick start in the README from clone to running app.

### Fixed
- Re-running a script numbers its figures from 1 again, as MATLAB does after
  `close all`. Split keeps the newer figure on the right, and Move swaps the two
  shown figures instead of emptying a side.
- On the Live tab the Console's figure strip is hidden, since live scripts draw
  their figures inline; "Open in window" pops one out larger.
- PDF report export works with MiKTeX. It also looks in MiKTeX's and TeX Live's
  default folders, tries the next engine if one fails, and shows TeX's own error
  line.
- Several fixes for current numpy, scipy and PySide6, including SVG figure
  export and algebraic loops that the solver had wrongly reported as not
  converging.

## Before 0.9 - as FauxMatlab, September and October 2026

Private builds, called FauxMatlab at the time (Evans was named in 0.9.0).
Everything here is part of 0.9.0. In short:

- **23 September, the first build.** Classical and modern control over one live
  model, a block-diagram simulator, and a MATLAB-shaped command window with a
  workspace browser and docked figures. Closed loops solved exactly from the
  block diagram, an LTI Viewer, a Control System Designer and a PID Tuner, and
  `--check`, a headless self-test.
- **23 to 24 September, the interface rework.** Three workspaces on a rail
  (Analyse, Model, Console) instead of eight tabs, a grid of one, two or four
  views of the same live model, and a context bar showing the loaded model with
  its stability and margins.
- **24 to 30 September, panes and the simulator.** Analyse became panes only,
  with hover readouts, Bode asymptotes, the minimum-phase split (`mpsplit`),
  alignment snapping and Tune... on PID blocks in the simulator.
- **3 to 5 October, Day and Night.** The concrete Day and asphalt Night themes;
  plots, diagrams and the canvas follow the theme.
- **16 October, MATLAB scripts and live scripts.** The Script tab runs MATLAB as
  written (matrices, indexing with `end`, control flow, local functions, cells,
  structs), with a real editor and debugger; the Live tab opens and saves `.mlx`
  and live `.m`, with LaTeX, PDF and HTML export.
