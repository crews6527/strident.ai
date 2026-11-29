# Verification: 3.3.11

Checks run November 29, 2026 (UTC) on Linux with CPython 3.12. Qt could not load in that
environment, so no GUI module was executed there; the full suite is covered by CI instead. The
Windows desktop, a real Ollama generation, the Tailscale phone path and the release tag itself
were not exercised either; each is listed under [Not verified](#not-verified-here). Records for
earlier builds are in [verification history](history/verification.md) and are not evidence for
this release.

## What changed in this release

- New local content generators (`pcs_agent/content.py`): `Generate Instagram posts` writes a
  caption and a branded PNG card per saved product into the configured Instagram content
  folder and queues a READY post in `manifest.json`; `Create YouTube pack <id>` writes
  `pack.md` and `metadata.json` under `workspace/youtube_packs/`. Captions stay within 2,200
  characters and pack fields within YouTube's title, description and tag limits. Existing
  captions, cards and holds are kept, and both tools need no account, key or network call.
- An optional `rewrite=model` pass (`Rewrite Instagram posts`, `Rewrite YouTube pack <id>`)
  sends the draft to the local model selected in Settings with `CORE_POLICY` attached, then
  trims the answer to the 2,200/5,000-character limits and restores a missing checkout link,
  hashtags or chapter list. With no model, an unreachable server, a timeout or a truncated
  answer the template is written and the fallback is reported, so a failed rewrite never
  blocks the draft; a replaced caption keeps `caption.previous.txt`.
- `open netflix`, `open youtube`, `open gmail` and the other names in `SITE_ALIASES` hand their
  real URL to the default browser instead of asking for desktop-app registration. Only an exact
  name in that table is treated as a site, so an ordinary word still routes to app registration,
  a registered app of the same name still launches, and a model-issued `open_app` for one of
  those names falls back to the browser.
- The build reports 3.3.11 in `pcs_agent/__init__.py`, CHANGELOG.md, README.md and
  START-HERE.txt, and a test now fails when those disagree.
- New shipped documentation: SETUP.md, CONFIG.md, API_REFERENCE.md.
- `verify_manifest.py` / `Verify-Manifest.cmd` verify or regenerate `SHA256SUMS.txt`. CI runs the
  full unit suite on Linux, dry-runs the release-tag script and its signature check on Windows,
  and applies this package over a v3.3.9 installation on Windows.
- `SHA256SUMS.txt` is signed (`SHA256SUMS.sig`, RSA PKCS#1 v1.5 SHA-256) and checked against the
  `release_key.json` installed by the previous release, by that installation's own
  `apply_update.py` rather than the download's. It protects the update path only as far as the
  installed key goes: a tampered package is refused by installed code, while the first signed
  installation still trusts the key inside the package. Keys under 2048 bits are refused. A
  commit that ships `release_key.json` without a matching `SHA256SUMS.sig` fails `verify_manifest.py`
  and a dedicated CI step, so it cannot land unsigned. No
  production key exists yet, so packages install unsigned today.
- `Tag-Strident-Release.ps1` refuses to tag a commit whose `release_key.json` has no matching
  `SHA256SUMS.sig`, records the signature result in the annotated tag message, and gains
  `-VerifySignature`; `tests/tag_signature_smoke.ps1` shows the refusal on an unsigned commit in a
  scratch repository.
- `Apply-Strident-Update.cmd` now deletes source files the new manifest no longer lists (archived
  or renamed docs) and restores them if verification fails; files outside the package are never
  touched. A failed update also reinstalls the dependency versions recorded before it applied the
  new pins, so rolled-back source is never left on the new pins.
- Repair reports, dated test and idle results, and the earlier audits moved to `docs/history/`,
  so `docs/` describes this build only. `docs/live-preview.md` lost a stale "historical" line but
  keeps the current phone setup text.

## Checks run for 3.3.11

| Check | Result |
| --- | --- |
| Named-site routing: `RoutingTests.test_named_sites_open_their_real_url`, `RoutingTests.test_unknown_names_still_need_registration`, `ToolTests.test_open_app_named_site_uses_default_browser`, `ToolTests.test_registered_app_wins_over_site_name` | 4 passed |
| `tests.test_core` (routing, tools, runtime, inventory) | 37 passed |
| `tests.test_version` (version format, newest CHANGELOG entry, uniqueness/order, README heading, START-HERE banner) | 5 passed |
| `tests.test_verify_manifest` (committed order, insertion, removal, checksum/missing/extra, untracked-file reporting, parse rejection) | 6 passed |
| `tests.test_install_update` (in-place update preserving settings and database, removal of files the new manifest drops, rollback restoring files and dependency versions, model diagnostic) | 16 passed, with `psutil` installed |
| `tests.test_release_signature` (signed package accepted, manifest changed after signing refused, another key refused, unsigned package refused while a key is installed, weak 512-bit key refused, delegation to the installed updater, and the `verify_manifest.py` gate: key without a signature, stale signature, weak committed key) | 17 passed, with a 2048-bit test key |
| `tests.test_content` (Instagram draft is READY and prepares for upload, rerun keeps an edited caption and a hold, long descriptions trimmed to 2,200 characters, YouTube pack inside the workspace and within field limits, missing folder and foreign manifest refused, direct commands and schemas, card is a valid PNG, model rewrite used and capped, model failure and unselected model fall back to the template, rewritten caption keeps `caption.previous.txt`, YouTube rewrite keeps chapters, link and limit, unknown rewrite value refused) | 13 passed |
| `tests/tag_signature_smoke.ps1` (unsigned commit allowed and recorded, key without a signature refused, signature over other bytes refused, matching signature accepted, dry run reports it) | 5 cases passed under PowerShell 7.4.6 on Linux |
| `windows-update` CI job (builds a v3.3.9 installation, applies this package with `Apply-Strident-Update.cmd`, checks the dropped files are pruned and `guard_strident.py --check` passes, then fails verification with a changed pin and checks the rollback restores every file and the previous `pyaes` version) | not run yet; the job was added in this release and its first result is the push that carries this page |
| Manifest: `verify_manifest.py` | "covers all 147 tracked source files", no missing, extra or mismatched entries |
| CI manifest job logic, emulated locally | `missing: []`, `extra: []`, 147 files |
| Signed package installed on a real v3.3.9 tree with a test key | key and signature copied, 11 dropped files pruned, `guard_strident.py --check` passed; a replaced download (its own key and self-signature) and an unsigned package were both refused before anything was copied |
| Replaced package run through the download's launcher, with the key already installed | launcher handed the update to the installed updater; it refused the self-signed package ("altered") and the installed `pcs_agent/compliance.py` was unchanged; a correctly signed package passed that check and continued |
| Each of the four release commits, extracted with `git archive` and re-hashed | manifest matches its own tree at every commit (136, 137, 140, 140 files) |
| Console API: 15 `/api/…` routes and 11 editable settings keys compared with `pcs_agent/server.py` | every route documented, none invented |
| Console API: ad-hoc probe of a real `ConsoleServer` on an ephemeral port | 31 HTTP checks passed (401 without a session, legacy key before setup, bootstrap gate, cookie flags, CSRF refusal then success, unknown settings key 400, member 403s, delete confirmation 400, bad password 429, unknown route/task 404, empty body 413, foreign `Host` 403, unreachable Ollama 500, export shape) |
| Version-drift guard: `__version__` set to 3.3.11 with the documents left at 3.3.10 | 4 version checks failed as intended; file restored |

The browser handoff in the named-site tests is mocked. They establish the dispatcher's choice and
its failure reporting, not that a page rendered in your default browser. The console API probe is
a one-off check run against this source tree, not a test that ships with the package.

### Release-tag dry run

`Tag-Strident-Release.ps1 -DryRun` resolved version 3.3.10 to commit `d1e195ce…` (the commit that
set `__version__`), created no tag and pushed nothing, under PowerShell 7.4.6 on Linux. The
Windows CI job now runs the same no-argument check twice, under PowerShell 7 and under Windows
PowerShell 5.1 — the shell the `.cmd` wrappers and the tagging PC use. Neither CI run's result
was observed when this page was written, so 5.1 execution is unproven here.

## Not verified here

- **The full unit suite on Linux.** This environment has no root access and lacks the Qt system
  libraries, so `python -m unittest discover -s tests -v` cannot import PyQt6 here. The `verify`
  workflow now runs it on `ubuntu-latest` for every push; that run's result is the evidence, and
  it was not available when this page was written. Installed packages for that job are the six
  pinned requirements plus `libegl1 libopengl0 libxkbcommon0 libgl1 libfontconfig1`.
- **Windows behaviour**: installation, shortcut, tray, native window, the release-tag dry run
  under Windows PowerShell 5.1, and the `windows-update` job that applies this package over a
  v3.3.9 installation (CI steps cover them; no result was seen here). Run
  `Install-Strident.cmd`, `Check-Strident.cmd`, `Verify-Idle.cmd` and the full suite on the target
  PC.
- **Real model generation**: no Ollama service or GPU in this environment, so no reply from a
  real model, no cold-load timing and no VRAM behaviour. Use `Test-Ollama.cmd` on your machine.
- **Phone access**: Tailscale Serve, the private hostname and the console access key are
  configured per computer; nothing here proves that path.
- **The release key**: no production key exists yet, so every package installs unsigned.
  Signature checking was exercised with a 2048-bit test key created for the tests, but no
  release has been signed and `Sign-Release.ps1` has not run (no PowerShell here).
- **The tag**: `v3.3.11` does not exist yet. It is created and pushed by running
  `Tag-Strident-Release.ps1` in a checkout where you can push.

## Reproduce these checks

```powershell
.\.venv\Scripts\python.exe verify_app.py
.\.venv\Scripts\python.exe -I guard_strident.py --check
.\.venv\Scripts\python.exe verify_manifest.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

On a machine where the package `.venv` exists, `python -m unittest discover -s tests -v` from the
package folder runs everything above; live-model tests skip unless `STRIDENT_LIVE_OLLAMA=1` is
set, and the Mac launcher test skips on Windows.
