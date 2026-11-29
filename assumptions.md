# Assumptions made while Leon was away

The overnight loop of 2026-11-29 answers questions that would otherwise wait
for Leon. Each answer comes from three independent research agents (web
sources: WCAG, semver.org, Qt docs and bug tracker, release-practice write-ups).
Each answer is an **assumption**: Leon can overturn any of them. Where code was
changed on the strength of one, the commit and `docs/HISTORY.md` say so.

## 2026-11-29

**All four confirmed by Leon on 2026-11-29** ("the assumptions all seem logical, so
I have no objections"). They are decisions now, not assumptions.

### 1. Do the corpus's open findings block 1.0? (ROADMAP, "Questions for Leon" 1)

**Assumed: no.** 1.0 ships with them written down as known limitations: the
three probes where MATLAB answers and Evans gives a clear error
(`categorical`; `'InputDelay'` and `'OutputDelay'`) and the three tolerance
differences. They go on a "Known limitations" list in the README and the site,
and they are fixed in 1.x.

- All three agents agree. semver's 1.0 promises a stable public API, not
  parity with MATLAB. The project's own rule ("no silent wrong answers") is
  already met, and a clear error is a loud failure.
- *Correction, 2026-11-29:* the list was incomplete, not wrong. The three tolerance
  differences are real (`ode45`, `margin`/`allmargin`, `stepinfo`; `LOOSE` in
  `tests/golden/test_matlab_reference.py`, 2 %). Three more probes (472, 476, 477:
  `linprog`, `quadprog`, `intlinprog`) are on that test's `KNOWN` list because their
  recorded MATLAB answers came from MOSEK, not MATLAB's solver; they await
  re-recording and are not tolerance cases. The README and the site now say so.
- One agent wants the tolerance differences fixed or listed before the tag. The
  list covers that.

### 2. Day theme's amber plot line, `#b8900a` at 2.73:1 (R9, contrast)

**Assumed: darken it until it clears 3:1 against the real plot background.**
The target is about `#a17f09`, but the ratio is measured with the WCAG formula
against the exact background in `ui/theme.py`, not by eye. The new colour must
stay distinct from the other series' colours.

- All three agents agree. WCAG 2.1 SC 1.4.11 counts chart lines as graphical
  objects that need 3:1.

### 3. Compare-set curves differ by colour only until the sixth (R9)

**Assumed: give every curve from the second on its own dash pattern** in
`plots.STYLES`, matching in the legend.

- All three agents agree (WCAG 1.4.1 and technique G111).
- One agent also suggests markers. Markers are not added, because they clutter
  dense frequency plots and dashes already give a second cue.

### 4. Reduced motion for the search field's animation (Phase 8 leftover)

**Assumed: add a "Reduce motion" preference, off by default,** that makes the
animation instant. No per-OS detection for now. If the installed Qt has
`QStyleHints.accessibility().motionPreference()` (Qt 6.10+), use it as the
default where present.

- Two agents recommend the preference; one would drop the animation or skip it
  entirely. WCAG 2.3.3 is AAA, so this is a nicety, not a compliance gap.
- Qt had no portable API (QTBUG-133042) until `QAccessibilityHints`.
