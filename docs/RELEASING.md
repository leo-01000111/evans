# Releasing Evans

## A release

1. On a branch: the version in `src/evans/__init__.py`, its section in `CHANGELOG.md` and
   in `site/pages/patch-notes.html`, and the counts in the README.
2. `ruff check .` and the full test suite.
3. Merge into `main`, then tag that commit `vX.Y.Z` and push the tag. GitHub tests it on
   three systems, builds the Windows and Mac files, runs their self-tests and publishes.
4. Replace the generated notes on the release page with the changelog's section.
5. Install it once from the website's button and start it.

From 1.0.3 on, a release normally carries a signed record that this repository's workflow
built it, which anyone can check with
`gh attestation verify FILE --repo leo-01000111/evans`. If GitHub could not make the
record, say so in the release's notes.

## A bad release

Evans only offers a version newer than the installed one, so taking a release away does
not help those who already have it. They need a higher version.

1. Mark the bad release as a pre-release: `gh release edit vX.Y.Z --prerelease`. Evans and
   the website's buttons then go back to the release before it.
2. Say in its notes what is wrong, and link the release to install instead.
3. Fix it and release the next patch number. Never move or reuse a tag, and never replace
   a file of a published release: its checksum would no longer be the published one.
