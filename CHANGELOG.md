# Changelog

Release history for the Strident.AI desktop application. The installed build identifies
itself with `pcs_agent.__version__`; the console title, the task log, `apply_update.py`
and Check-Strident (`diagnose_install.py`) all read that constant. The newest entry below
must match it — `tests/test_version.py` fails the build when they disagree — and each
release is tagged `v<version>` in Git.

## [3.3.11] - 2026-11-29

- `Generate Instagram posts` and `Create Instagram posts for <product-id>` write a caption
  and a branded card per saved product into the Instagram content folder from Settings, then
  add a READY entry to `manifest.json`, so `Prepare next Instagram post` has real media and a
  caption to hand over for manual upload. An existing caption, card or hold is never
  overwritten, and a manifest this app does not recognise is refused instead of replaced.
- `Create YouTube pack <product-id>` writes `pack.md` and `metadata.json` under
  `workspace/youtube_packs/`: three title options, a description, tags, thumbnail text and
  script beats, all inside YouTube's field limits. Nothing is uploaded or scheduled and no
  channel data is read.
- `Rewrite Instagram posts` and `Rewrite YouTube pack <id>` (also `rewrite=model` on either
  tool) add an optional pass through the local model selected in Settings, with the permanent
  policy attached and an instruction to keep every stated fact, the checkout link, the hashtags
  and the planned chapters. The rewrite is trimmed to the 2,200-character caption or
  5,000-character description limit, and the checkout link and hashtags are restored if the
  model drops them.
- The template is still written when no model is selected, Ollama is unreachable, the call
  times out or the answer is empty or truncated: the result reports the fallback and its reason
  instead of failing the draft, and a rewritten caption keeps its previous text in
  `caption.previous.txt`.
- Both generators build only from the saved product record, so they invent no benefits and
  claim no page counts or results the store has not checked.
- The build constant, this changelog, the README, START-HERE and the integrity manifest
  report 3.3.11.

## [3.3.10] - 2026-11-27

- `open netflix`, `open youtube`, `open gmail` and the other names in `SITE_ALIASES`
  (`pcs_agent/tools.py`) now hand their real URL to the default browser instead of
  stopping at "not registered. Add its executable in Settings > Apps."
- The table is explicit and matched on the whole name only, so an ordinary word still
  routes to desktop-app registration and a custom app registered under the same name
  still launches its executable. A model-issued `open_app` call for a named site also
  falls back to the browser handoff.
- The build constant, this changelog, the README, START-HERE and the integrity manifest
  all report 3.3.10.

## [3.3.9] - 2026-11-26

- Apply-Strident-Update accepts the packaged Mac launchers and `diagnostics/` files again.
  The package path rules now live in `apply_update.source_path_allowed`, which the CI
  manifest check also uses, so the updater validates the package it ships with instead of
  rejecting `Install-Strident.command`.
- CI now fails when the committed `SHA256SUMS.txt` manifest drifts from the tracked
  source tree, so a release cannot ship with stale checksums or a listed file that is
  missing from the package.
- The build constant, this changelog, the README, START-HERE and the integrity manifest
  all report 3.3.9, so the console title, task-log header and Check-Strident agree.

## [3.3.8] - 2026-11-20

- Configurations created by 3.3.4 migrate their shipped 120-second first-response wait to
  240 seconds and their 180-second worker inactivity wait to 300 seconds once, so an
  upgrade no longer times out before the model can answer.
- The first-response timeout message names `model_timeout` and states that the wait
  includes loading the model; the phone settings page accepts the same 2-600 second waits
  as the desktop app instead of capping them at 120 seconds.
- Releases are recorded here and tagged, and Check-Strident reports the installed build's
  version and verifies it against this file.

## [3.3.7] - 2026-11-08

- A writing request that adds an explicit action clause keeps the matching tool, so
  `Review my product listing and save the draft` saves a draft instead of ending as text.
- Shipped-default migration runs once and is marked in the configuration; a deliberately
  chosen 512 output tokens or 4096 context tokens is no longer raised on every launch.
- The Agent teams page keeps unsaved bot edits when a bot is reordered, added or removed.

## [3.3.6] - 2026-11-08

- Text requests are answered without being forced through tools; the model wait, context
  and reply budgets are larger and streamed text is journaled in batches.
- Saved agent teams: up to six bots per team with their own role, optional model and
  instruction, run in order with `/bots <team-id> :: <task>` as separate text-only calls.

## [3.3.5] - 2026-11-05

- An exception raised inside a Qt callback no longer aborts the window; the failure is
  reported and the affected action ends.
- Mac desktop launch support (`Install-Strident.command`, `Launch-Strident.command`) and
  native Windows and Mac desktop task flows verified in CI.

## [3.3.4] - 2026-11-03

- Fixed the Qt 6 startup crash and verified a real desktop task flow.
- Startup exceptions are preserved in a log, and a standalone settings and instance-lock
  diagnostic was added.

## [3.3.3] - 2026-10-29

- Restored the repaired runtime, account controls, policy and private live testing that
  match the verified package.
- Complete Windows desktop shortcut creation and updated integrity checksums.

## [3.3.2] - 2026-10-26

- `/create` drafts, `/team` planner/creator/reviewer/editor calls, `/capabilities` limits
  and administrator `/image` against a separately installed local image API.
- Staged agent team support.

## [3.3.1] - 2026-10-26

- Restored repaired runtime, account controls and policy, with private live testing.

## [3.3.0] - 2026-10-15

- Progress-aware task deadlines and a private live console.
- Browser console, durable task traces with explicit retry/export, and private phone
  access through Tailscale.
- Retained the Store, Memory, Website, coding and CurbSentry adapter pages.

## [3.2.3] - 2026-10-12

- Explicit compliance routing and verified local updates.

## [3.2.1] - 2026-10-11

- Audited pypdf security update.

## [3.2.0] - 2026-10-11

- Python coding projects with restricted Docker tests and bounded repairs.

Releases before 3.2.0 (3.1.x) predate this changelog and are recorded in the Git history.
