# Verification: 3.3.44

Checks run December 3, 2026 on Windows 11 with CPython 3.12.10 in the package virtual
environment, and earlier on Linux with CPython 3.12. On Linux, Qt loaded offscreen from a venv
built from `requirements.txt`, with its system libraries extracted into a local directory, so the
GUI tests in `tests/test_ui.py` executed and the page sizes below were measured; the packaged
Windows desktop, a real Ollama generation, the Tailscale phone path and the release tag itself were
not exercised, and each is listed under [Not verified](#not-verified-here). Records for earlier
builds are in [verification history](history/verification.md) and are not evidence for this
release; the 3.3.15–3.3.37 checks listed below were re-run unchanged by the full suite on this
tree.

## What changed in this release

- (3.3.44) A download can be checked against its release tag before anyone installs it.
  `verify_release_download.py`, wrapped as `Verify-Release-Download.cmd` and
  `Verify-Release-Download.command`, takes the downloaded `.zip` and the tag, reads the `SHA256:`
  line from that tag's annotated message - `git cat-file tag` in a checkout, otherwise `gh api`,
  otherwise the public API - hashes the file and compares. Exit 0 matched, 1 refused, 2 could not
  check. A mismatch prints the expected and actual hashes and says not to extract the file or run
  anything from it, that a `SHA256SUMS.txt` inside the folder cannot settle it because it arrived
  in the same download, to delete it and download the asset again from the release URL, and to
  report both hashes if a fresh download still differs. A tag with no `SHA256:` line is reported
  and nothing is assumed. Held by `tests.test_verify_release_download`, which builds a real
  archive and a real annotated tag in a scratch repository: `Ran 5 tests in 19.1s ... OK` for the
  accepted file, a repacked copy (an extra entry), a truncated copy (half the bytes), a tag
  without the line, and a missing path. The GitHub path was run against this repository's own
  `v3.3.44` tag object (`ac5a1fb8…`): `gh api` read it and the checker refused, correctly, because
  that tag predates the archive step and carries no hash. This repository is private, so the
  anonymous API answers 404 and the asset itself is only downloadable by a signed-in account;
  which account delivers the download is a separate decision, not something this checker settles.

- (3.3.44) The release's download is now the archive the tag hashes, not a source snapshot.
  `Tag-Strident-Release.ps1` builds `dist/strident-ai-<version>.zip`, creates and pushes the tag,
  then publishes that ZIP as the GitHub release asset for the tag (`gh release create`, or
  `gh release upload` when the release already exists) with its SHA-256 in the release notes, and
  reads the release back with `gh api` to compare what GitHub reports with this file: the size
  always, and the `sha256:` digest when GitHub reports one. An asset already published with
  different bytes is compared and never replaced, and the script stops before it tags when `gh`
  is missing or the remote is not on github.com, so a tag cannot name a download that was never
  published; `-RepoSlug owner/repo` names the repository when the remote is a mirror, and
  `-DryRun` prints the download URL it would publish while uploading nothing. Install
  instructions point at that asset, because GitHub's "Source code" ZIPs are generated from the
  repository on demand and do not hash to the published value.

  Verified here against a stub `gh` on `PATH` in a scratch repository, which records every call
  and hashes the file it is given: the flow test asserts the printed
  `https://github.com/example/strident-ai/releases/download/v3.3.31/strident-ai-3.3.31.zip`,
  that `gh release create` received that tag and that archive, that the release notes carry the
  archive's SHA-256 and say it is not the source ZIP, and that a pre-existing asset with a
  different digest stops the run with both digests named and neither `release create` nor
  `release upload` called. The script parses under Windows PowerShell 5.1, and `-DryRun` on this
  tree prints `Package: strident-ai-3.3.44.zip`, the archive's SHA-256 and
  `Dry run: would publish it as the release asset for v3.3.44 in crews6527/strident.ai,
  downloaded from https://github.com/crews6527/strident.ai/releases/download/v3.3.44/strident-ai-3.3.44.zip`.
  No release asset has been uploaded, so that URL does not resolve yet: publishing it needs the
  owner's go-ahead to create the release for the already-pushed `v3.3.44` tag. That tag was
  created before this step existed, so its own message has no `Package:`/`SHA256:` lines; the
  release notes created now carry the hash, and the next version number is what gives a tag whose
  message names its archive.

- (3.3.44) The release tag now records the download, not only the source tree.
  `Tag-Strident-Release.ps1` builds `dist/strident-ai-<version>.zip` with `git archive` from the
  release commit and puts `Package:` and
  `SHA256:` lines in the annotated tag message, so the release note that travels with the tag
  names the exact bytes a customer unzips. `SHA256SUMS.txt` covers the tracked source files and
  cannot make that claim: a manifest that verifies says nothing about a truncated or repacked
  ZIP, and the installer a customer double-clicks lives inside the archive. `-ArchiveDir` moves
  the output, `-DryRun` builds the archive under the temporary folder, prints the hash and
  deletes it, and `-VerifySignature` builds nothing. Measured with `-DryRun` on this tree: it
  resolved `v3.3.44` to commit 8b86ca7 and printed `Package: strident-ai-3.3.44.zip` and
  `SHA256: c016361fb5078996f75c2b315318749cd7b9e1069da144a178f7efc69b0ec73e`, then `DRY RUN OK`,
  with the signature verified by key `strident-release-1`. Held by
  `tests.test_release_tag_flow.FetchedReleaseCommitTests.test_fetch_retry_in_an_installed_copy_finds_the_new_release_commit`,
  which tags a scratch repository and then checks the archive on disk, the
  digest inside the pushed tag message, and the file list inside the ZIP. The archive is built and
  hashed, not uploaded: publishing it as a release asset is still a manual step, so a customer
  downloading GitHub's source ZIP will not match this hash.

- (3.3.44) A request to optimize this computer is answered from measurements, not the model.
  `direct_command` recognises `help optimize this device so you are able to function better`,
  `optimize my PC`, `make this computer faster`, `help this device run better` and `Make Strident run
  faster`, and routes them to the new `device_advice` tool. It reports the operating system, physical
  and logical core count, peak MHz, total and available memory, free disk in the settings folder,
  the selected model and the settings that govern a run, then names only the settings that do not
  fit those measurements: threads below the logical core count, `keep_alive` of `0` or `30s`, a
  context below 2,048 tokens, more than 512 output tokens on four or fewer logical cores, a task
  ceiling not longer than the first-response wait, and under 4 GB of available memory. It makes no
  network request and constructs no model client. Measured on this computer through `execute` with
  `pcs_agent.runtime.Ollama` patched to raise: status `complete`, route `direct`, tool
  `device_advice`, and a reply naming `Windows 11`, `4 cores, up to 1700 MHz`, the 15.2 GB of total
  memory, the free disk and the settings in effect. The same sentence took 80.2 s through
  `qwen3:0.6b` and failed at 240 s with `qwen3.5:2b`; this route answers in under a second. A
  request that only mentions a device keeps the writing route, so `optimize my website copy` and
  `Write a blog post about optimizing this computer` are unchanged. Held by
  `tests.test_core.RoutingTests.test_device_optimization_requests_take_the_measured_route`,
  `tests.test_core.RuntimeTests.test_device_advice_never_calls_ollama` and
  `test_device_advice_names_settings_that_do_not_fit_this_computer`. Tokens per second and
  first-token time are not measured by this route, and the reply says so.

- (3.3.43) The PDF reader moves from pypdf 6.21.1 to 6.21.4, clearing the ten open high-severity
  advisories: GHSA-6c7f-9265-g8fw, GHSA-jr96-gvgh-j3r4 and GHSA-gmh7-3g9r-mjh5 need 6.21.2;
  GHSA-x3rh-gjgm-fmqc, GHSA-62m5-6wh8-28x7, GHSA-4vqv-7265-gm2w and GHSA-42gh-23hr-vphw need
  6.21.3; GHSA-mfr5-77xh-9j7h, GHSA-cggf-277g-3q54 and GHSA-5849-834g-hvw5 need 6.21.4. All ten
  concerned malformed-PDF loops or memory use in the Store page page-count audit, which parses a
  user-selected file of at most 100 MB. `requirements.txt`, `THIRD_PARTY_NOTICES.md`,
  `licenses/pypdf-6.21.4.txt` and `docs/dependency-audit.json` carry the pin. Measured on this
  tree: `pip install pypdf==6.21.4` replaced 6.21.1, `pip check` reported no broken requirements,
  the installed version reported 6.21.4, and the full suite passed on the new pin: 426 tests, OK,
  3 skipped.

- (3.3.42) The ZIP-preview guard message no longer says Windows extracted only the one file. A
  single `.cmd` copied out of an extracted folder produces the same missing-companion state, so
  each of the five wrappers now prints `This is not a complete Strident folder: <file> is missing.`
  and tells the user to extract the whole ZIP and run the right command there. The redundant
  "no PowerShell/Python error" assertions and manual cleanup left the test, which now uses
  `subTest` so a failure names the wrapper. Measured on this tree: each wrapper copied alone into
  an empty folder printed that message and exited 1; `tests.test_launcher_wrappers` repeats that
  in `cmd.exe` and asserts the guard precedes the real work for all five.

- (3.3.41) The ZIP-preview guard covers the launch and update commands. Started from inside the
  downloaded ZIP, `Launch-Strident.cmd` reported `The dedicated Python environment is missing. Run
  Recover-Strident.cmd.` and `Apply-Strident-Update.cmd` let `py` print a missing-file error,
  although the companion command it named is not in the extracted temp folder either. Both now
  check for `guard_strident.py` / `apply_update.py` beside themselves first, print that the whole
  ZIP must be extracted, and exit 1 without starting Python; a real installation whose `.venv` is
  missing keeps the `Recover-Strident.cmd` message. Measured on this tree: each of the five
  wrappers copied alone into an empty folder printed `... is missing next to this file` and
  `Extract the whole ZIP ...` and exited 1. `tests.test_launcher_wrappers` repeats that in
  `cmd.exe` and fails a wrapper that starts its companion before the guard.

- (3.3.40) A launcher started from inside the downloaded ZIP says to extract it. Double-clicking
  `Create-Desktop-Shortcut.cmd` in the Explorer ZIP preview made Windows extract only that file to
  `%TEMP%\<id>_strident.ai-strident.ai.zip.<n>\strident.ai-strident.ai\` and run it there, so
  `Create-Desktop-Shortcut.ps1` was absent and PowerShell printed `The argument '...\Create-Desktop-Shortcut.ps1'
  to the -File parameter does not exist`. `Create-Desktop-Shortcut.cmd`, `Install-Strident.cmd` and
  `Recover-Strident.cmd` now test for their `.ps1` beside themselves first, print that the whole ZIP
  must be extracted, and exit 1 without starting PowerShell. Measured on this tree: each wrapper
  copied alone into an empty folder printed `... .ps1 is missing next to this file` and `Extract the
  whole ZIP to a folder ...` and exited 1; `tests.test_launcher_wrappers` repeats that in `cmd.exe`
  and fails a wrapper that calls `powershell.exe` before the guard.

- (3.3.39) The integrity check names a tracked file the manifest does not list. `verify_manifest.tracked_files`
  now returns every path git tracks, and `problems` compares those with `SHA256SUMS.txt` instead
  of filtering through `apply_update.shipped_file`, which had hidden the three `.cpgz` launcher
  archives committed at the root: tracked, present in the checkout, and absent from the manifest
  with no complaint. Those archives are removed. A tracked path the package cannot ship is now
  reported as `tracked but not listed: <path> (the package does not ship this path; remove it from
  git)`; `.github/`, `.devcontainer/`, `.gitattributes`, the manifest and its signature stay
  outside the comparison, and `--write` does not list the path, so the fix is to untrack it. CI's
  `manifest` step calls the same `tracked_files`/`manifest_names` helpers instead of filtering on
  its own. Measured on this tree: `Verify-Manifest.cmd` exits 0 and reports `SHA256SUMS.txt covers
  all 150 tracked source files` with 153 tracked paths, three of them repository-only.
  `tests.test_verify_manifest` adds `test_problems_names_a_tracked_file_the_package_does_not_ship`,
  `test_repository_only_paths_do_not_need_a_manifest_entry` and
  `test_write_leaves_a_tracked_path_the_package_cannot_ship_out`.

- (3.3.38) Release signing is live. `Sign-Release.ps1 -CreateKey` created a 3072-bit RSA key on this
  computer and wrote the public half to `release_key.json`; `Verify-Manifest.cmd --write` rebuilt
  `SHA256SUMS.txt` with the key listed, and `Sign-Release.ps1` signed that rebuilt manifest into
  `SHA256SUMS.sig` (`Sign-Release.ps1 -Verify` then reports `OK: SHA256SUMS.sig matches
  SHA256SUMS.txt for key strident-release-1.`). Because a key now ships,
  `verify_manifest.signature_problems` and `apply_update.check_signature` refuse a tree or download
  whose manifest changed after signing, and one that arrives without a signature at all, naming it
  as a signature problem rather than a stale manifest. Both `manifest` CI steps print the same
  block through `verify_manifest.report_signature_problems`, so a commit that lands the key
  unsigned, or edits a shipped file after signing, fails CI instead of reaching a customer.
  Measured on this tree: with `SHA256SUMS.sig` moved aside, `Verify-Manifest.cmd` exits 1 naming the
  missing signature, and with one byte appended to a shipped file it exits 1 naming a signature
  that no longer verifies; the signature is restored and both checks pass again. `Sign-Release.ps1`
  wrote `release_key.json` with `Set-Content` on every run, which appended a CRLF to a shipped file
  (Windows Git stores it as LF, so the committed digest failed on a Linux checkout); it now writes
  that file with `[IO.File]::WriteAllText`, only when it is missing or names another key, and
  `tests/tag_signature_smoke.ps1` signs and verifies in a scratch repository and asserts the key is
  byte-identical afterwards. The private key (`release-key.private.xml`, ignored by git) stays on
  this computer and was never committed.

- (3.3.37) `Tag-Strident-Release.ps1` with no `-Commit` searches fetched refs when resolving the
  release commit. The fetch retry already ran `git fetch origin`, but `Find-ReleaseCommit` used
  `git log --format=%H -- pcs_agent/__init__.py release_key.json SHA256SUMS.sig`, which walks only
  HEAD; an installed copy whose files report the new version but whose HEAD is an older commit
  therefore still stopped with `Could not find a commit that reports __version__ = "..."` after a
  successful fetch. The search is now `git log --all HEAD`, so the fetched
  `origin/strident.ai` ref participates. The retry also throws `git fetch <remote> failed` when the
  fetch fails; previously it fell through to the generic `Could not find a commit` message. The
  regression test `tests.test_release_tag_flow.FetchedReleaseCommitTests.test_fetch_retry_in_an_installed_copy_finds_the_new_release_commit`
  builds a bare remote, pushes a 3.3.31 commit on `strident.ai`, copies an installed checkout whose
  working files report 3.3.31 while HEAD and `refs/remotes/origin/strident.ai` still point at the
  3.3.30 commit, and runs the real script there with no `-Commit` and no `-DryRun`. The script's own
  `git fetch origin` must reveal the release commit; the test asserts the fetch message, the
  resolved commit, and that `v3.3.31` was pushed to the remote at that commit.
- (3.3.37) `README.md` names the tag the current release carries. Its Build version paragraph
  said `the current release is tagged v3.3.32` while the build reported 3.3.37, and the
  `Tag-Strident-Release.ps1` description resolved `v3.3.30` and quoted `__version__ = "3.3.27"`,
  so the page described a release two builds behind the code. The tag claim now reads `v3.3.37`,
  the resolution examples are generic (`v<version>`, `__version__ = "<version>"`,
  `refs/tags/v<version>`), the verification pointer names 3.3.37, and the updater's task-log
  example no longer pins an old build. `tests.test_version` gains
  `test_readme_names_the_tag_the_current_release_carries` and
  `test_readme_release_text_names_only_the_current_version`; the second fails when the tag
  paragraph, a version in the `Tag a release` section, or the verification pointer names another
  build, so the documented tag cannot drift from `pcs_agent.__version__` again.
- (3.3.36) `Apply-Strident-Update` checks the desktop shortcut starts the folder it just updated.
  `ensure_desktop_shortcut` in `apply_update.py` reads `Strident.AI.lnk` from Windows'
  `DesktopDirectory` (including a OneDrive-redirected desktop) through PowerShell, takes the
  installation folder from the `Launch-Strident.cmd` path in the shortcut's arguments (falling back
  to its working directory), and compares both folders after resolving them. When they differ it
  prints both and asks `Point the desktop shortcut at the updated folder? [Y/n]`; yes runs the
  updated folder's `Create-Desktop-Shortcut.ps1`, no prints the `Create-Desktop-Shortcut.cmd`
  command. A missing shortcut gets the same create offer. A scripted update (redirected stdin)
  never prompts and prints the command instead, and a shortcut read or write failure leaves the
  completed update alone. The check also runs after the installed-updater delegation path returns
  zero, and is skipped on macOS. Covered by six cases in `tests.test_install_update`, including
  matching, mismatch, refusal, missing, scripted and failed-retarget.
- (3.3.35) The compliance route reports a host cookie challenge instead of solving it.
  `pcs_agent/compliance.py` passes `browser_cookie=False` again, so
  `Check my website for compliance` on `https://promptcopystudio.42web.io` collects the
  challenge page as a blocker, as `docs/compliance-checks.md` states; `same_origin` stays in
  `ToolRunner.website_audit`, `website_links` and `read_web`, so the direct tools still solve the
  configured site's challenge. `pcs_agent/tools.py` now says `This host requires a browser cookie.
  Use Check my website for the site in Settings or read <url> to read it directly; the compliance
  check does not use browser cookies.` Covered by the replaced 3.3.28 pair:
  `tests.test_compliance.ComplianceTests.test_compliance_route_never_uses_a_browser_cookie`
  (configured and other hosts both pass `browser_cookie=False`) and
  `test_cookie_blocker_names_the_direct_routes` (the real `fetch` gate message names
  `Check my website` and `read https://gated.example.com/page`). The full suite passes on this
  computer; the live gated site was not requested again.
- (3.3.34) The Windows CI suite added in 3.3.33 caught a real Windows-only failure on its first
  run (run `46916756206`): `test_launch_from_the_shortcut_folder_is_silent` failed on
  `windows-latest` (and on `macos-15-intel`) with `Running build 3.3.33 in
  C:\Users\runneradmin\AppData\Local\Temp\…\installed app` against `Installed build 3.3.33 in
  C:\Users\RUNNER~1\AppData\Local\Temp\…\installed app`, and on macOS with `/private/var/…`
  against `/var/…`. The 411-test run reported `FAILED (failures=1, skipped=2)` on Windows, so the
  job failed before the new explicit suite step and the platform alias never reached the owner.
  `same_folder` now resolves both paths with `Path.resolve()` before comparing, and a
  POSIX symlink test (`test_same_folder_through_a_symlinked_alias_is_silent`) holds the alias
  behaviour; the local full suite passes. `Test-CheckoutShipsKey` in
  `Tag-Strident-Release.ps1` now asks `git ls-tree` instead of `git cat-file -e`, because git 2.56
  writes a fatal line for the absent `release_key.json` that Windows PowerShell 5.1 with
  `$ErrorActionPreference = 'Stop'` turns into a terminating error; the no-argument dry run
  completes under PowerShell 5.1 on this computer and in the Windows CI step.
- (3.3.33) A copy started from another folder names both builds and folders. `guard_strident.py`
  had no reference to the desktop shortcut, so a launch from an extracted folder was recognisable
  only from the task-log header. It now resolves the signed-in user's desktop with
  `SHGetKnownFolderPath` (including a desktop redirected to OneDrive), reads `Strident.AI.lnk`,
  takes the `Launch-Strident.cmd` path from the shortcut's UTF-16LE arguments and compares that
  folder with the running folder. Measured on this computer: from
  `C:\Users\crews\Downloads\strident.ai-strident.ai\strident.ai-strident.ai` (3.3.32) it printed
  `BUILD NOTICE: this is not the folder the desktop shortcut starts.`, `Running build 3.3.32 in
  C:\Users\crews\Downloads\strident.ai-strident.ai\strident.ai-strident.ai`, `Installed build
  3.3.33 in C:\Users\crews\Downloads\strident.ai-strident.ai (2)\strident.ai-strident.ai
  (desktop shortcut C:\Users\crews\Desktop\Strident.AI.lnk)` and `This copy is older. Close it
  and start Strident.AI from the desktop shortcut.` The same notice was in the startup log, and it
  printed before the integrity check refused that copy's modified guard. From the shortcut's own
  folder (3.3.33), `guard_strident.py --check` printed only `PASS: package integrity, pinned
  dependencies and configuration. No model or task was run.`, with no notice. Covered by
  `tests.test_build_notice` (9 tests: build read, missing folder, shortcut parsing, a shortcut
  without the launcher, older, newer, same build in another folder, the shortcut's own folder, and
  no shortcut). The sentences the 3.3.14–3.3.32 notes route are also held in one table,
  `RoutingTests.test_every_3_3_14_to_3_3_32_sentence_keeps_its_route` (44 rows: live facts,
  writing that stays text, the clock/calculator/converter, a trailing wake word, grounded
  marketing, compliance, leading wake words and typed tool names), so a sentence that lost its
  route fails by that sentence instead of in a live Ollama timeout.
- (3.3.33) CI runs the full unit suite on `windows-latest`. The `Run the full unit suite` step was
  gated to `runner.os == 'Linux'` and the Windows job ran only `test_entrypoint.py`, so the
  platform-only failures fixed in 3.3.31 were named by `Install-Strident.cmd` instead of by the job
  that gates a push. That step now runs on every matrix runner, with
  `STRIDENT_TEST_QT_PLATFORM=windows` for the entrypoint test on Windows and the rest of the suite
  offscreen; the Windows entrypoint-only step is removed because the suite runs it. The
  installer-equivalent `verify_app.py` check stays. The same command on this computer ran 411
  tests with `OK (skipped=2)`; the Windows job for the release commit is the CI evidence.
- (3.3.32) A typed tool name and a wake word after an app name take their direct routes.
  `direct_command("system_health")` returned no match before, so the request was treated as
  writing and no tool was offered; it now returns `('system_health', {})` beside `System health`.
  `open_app("Notepad Strident")` looked up an app by that name and raised; it now launches the
  registered `notepad` executable, while `open_app("Strident")` still looks up an app named
  Strident. Covered by `tests.test_core.RoutingTests.test_a_typed_tool_name_routes_directly` and
  `tests.test_core.ToolTests.test_wake_word_after_the_app_name_is_not_part_of_the_app`.
- (3.3.31) `Install-Strident.ps1` completes its verification step on Windows. Five tests failed there
  for platform reasons and no assertion was relaxed: `text_file` in `pcs_agent/store.py` returns a
  caption with one line ending, the caption and updater tests resolve the temporary root they
  create, the launch-guard test kills and waits for its child before the temporary folder is
  removed, and the coding-cancel test waits against one 20-second deadline. The full suite
  (`python -m unittest discover -s tests -v`, CPython 3.12.10, `QT_QPA_PLATFORM=offscreen`,
  `PYTHONUTF8=1`) ran 399 tests with `OK (skipped=2)`; the same command on 3.3.30 reported
  `FAILED (failures=3, errors=2, skipped=2)`. `verify_app.py` runs this same suite, so the
  installer's verification step uses it unchanged.
- (3.3.30) A grounded marketing write is answered as writing, verified against the live page.
  `ToolRunner.website_audit` on `https://promptcopystudio.42web.io` returned `ok: true`,
  title `Products | Prompt Copy Studio`, no issues and 4000 characters of page text in 1.75s, and
  `store_products` returned `ok: true` with 0 local records, so the live page does not fail. The
  composed prompt the model received was 3480 characters with the page text capped at 2500. On that
  prompt `explicit_action` returned true (side-effect verbs inside the quoted page text), so the
  writing step was routed as an action request and the run reported
  `No action was performed: this model does not advertise tool support` with the text unused.
  `_execute(..., force_text=True)` now keeps that step text-only and it returns `complete` with
  `Marketing content written from the collected website and product facts.` Covered by
  `tests.test_repair.ModelRoutingTests.test_marketing_write_stays_text_only_whatever_the_page_says`.
  The live model itself was not run: the Ollama client was replaced with a stub that records the
  request, so generation quality is unverified.
- (3.3.29) A command that begins with the wake word takes the direct route. `direct_command`
  rewrote only polite prefixes, so `Strident open Notepad` returned no direct match and the run sat
  in `Requesting qwen3.5:2b from Ollama`, as reported from a 3.3.21 console. `WAKE_PREFIX` now
  removes one leading `Strident`/`Strident.AI` (optionally after `hey`, `ok` or `okay`, with any
  comma, colon or semicolon) before the direct-command checks. Covered by
  `tests.test_core.RoutingTests.test_wake_word_prefix_keeps_direct_commands_direct`, which also
  holds `Open Strident` as an app name and `Strident open Notepad and search the web` on the model
  route.
- (3.3.28) A compliance check reads the website in Settings through its host cookie challenge.
  Measured on 2026-12-01 with `curl -A 'StridentAI/3.1 (desktop task assistant)'`: the configured
  `https://promptcopystudio.42web.io` answered HTTP 200 with an 852-byte page carrying the
  `slowAES`/`__test=` challenge, which is the page the 3.3.21 run reported as
  `This host requires a browser cookie` after `Check my website` had read the same host. The
  compliance check now solves that challenge only when the inspected address has the same scheme,
  host and port as the Website URL in Settings; `same_origin` makes that comparison for
  `website_audit`, `website_links` and `read_web` too. Covered by
  `tests.test_compliance.ComplianceTests.test_configured_site_may_solve_its_cookie_challenge`,
  `test_another_hosts_cookie_challenge_stays_a_blocker` and
  `tests.test_core.ToolTests.test_website_audit_solves_the_host_cookie_only_for_the_configured_site`;
  the challenge solve itself is exercised against a stub, not against the live host.
- (3.3.27) A marketing-content request that names the owner's website is grounded in the page and
  the saved product records. `marketing_site_request` returns the named site for `write marketing
  content for my website`, `create a launch post for my site` and `write sales copy for
  https://example.com/shop` (measured with a direct call: the configured Website URL, the configured
  URL, and the URL in the request respectively), and returns `None` for `write website copy for the
  homepage` and for the app's own internal writing prompts. `runtime.execute` then runs
  `website_audit` and `store_products` before `_execute` writes anything; the tests stub both tools
  and the model, and assert that the writing prompt carries the page text, product title and the
  instruction not to claim the site is inactive. With a stub model that must not run
  (`side_effect=AssertionError`) and a failed `website_audit` (`HTTP 403`), the task ends
  `needs_attention` with `no marketing content was written` and the check's own message, so no text
  is produced from memory. Covered by
  `tests.test_core.RoutingTests.test_marketing_content_request_naming_my_website_collects_site_facts`,
  `tests.test_repair.ModelRoutingTests.test_marketing_request_naming_my_website_is_grounded_in_site_and_product_facts`
  and `test_marketing_request_is_not_written_when_the_site_cannot_be_read`.
- (3.3.26) A weather question drops a trailing wake word from the place. `clean_place` removed a
  leading `Strident`/`Strident.AI` through `POLITE_PREFIX` but kept one at the end, so `what is the
  current temp in columbia, missouri strident?` asked `wttr.in` for `columbia, missouri strident`,
  the name measured at 3.3.25 as HTTP 500 `location not found`. `clean_place` now removes a trailing
  exact `Strident` or `Strident.AI` with the separator before it, so `direct_command` returns
  `('weather', {'place': 'columbia, missouri'})` for that question and `('weather', {'place':
  'Paris'})` for `What's the weather in Paris strident.ai?`; a place that is only `Strident` returns
  the empty place that uses the location this connection resolves. Covered by
  `tests.test_core.RoutingTests.test_weather_place_drops_a_trailing_wake_word`.
- (3.3.25) A weather question naming a place the endpoint cannot resolve says so. Measured with
  `curl -m 25` on 2026-12-01: `https://wttr.in/columbia%2C%20missouri%20stirdent?format=j1` (the
  place the 3.3.21 session extracted from `what is the current temp in columbia, missouri
  stirdent?`) answered `HTTP 500` with the body `location not found`, while
  `https://wttr.in/columbia%2C%20missouri?format=j1` answered `HTTP 200` with the JSON forecast, so
  the failure was the unresolvable name rather than an outage. `ToolRunner.weather` now reads that
  body and raises `The weather endpoint does not recognise 'columbia, missouri stirdent'. Type a
  city and region, for example Weather in Columbia, Missouri.`; an HTTP error with any other body
  reports its status (`The weather endpoint returned HTTP 503 for '<place>'`) and a connection
  failure reports that the request did not complete. Covered by
  `tests.test_core.WeatherTests.test_weather_tool_names_a_place_the_endpoint_cannot_resolve` and
  `test_weather_tool_reports_a_service_error_with_its_status`.
- (3.3.24) The first CI manifest step names a release-signature problem instead of a stale manifest.
  `apply_update.manifest_files` verifies `SHA256SUMS.sig` as well as the checksums, so a missing or
  stale signature raised its `ValueError` and that step printed `SHA256SUMS.txt is out of date: …`
  — pointing at a manifest that already matched the tracked tree. The step now calls
  `verify_manifest.report_signature_problems`, the same helper as the dedicated signature step, so
  both print `This commit ships release_key.json, so SHA256SUMS.txt must carry a matching
  SHA256SUMS.sig:` with the reason, and `SHA256SUMS.txt is out of date:` is kept for a manifest that
  really drifts. Measured by extracting both `run:` scripts from `.github/workflows/verify.yml` and
  running them in scratch git repositories holding the five required files, a manifest and a test
  key: with `release_key.json` and no `SHA256SUMS.sig`, step 1 exited 1 with `This commit ships
  release_key.json, so SHA256SUMS.txt must carry a matching SHA256SUMS.sig:` then `release_key.json
  is committed but SHA256SUMS.sig is missing; sign the manifest with Sign-Release.ps1 and commit
  the signature with it` — identical to step 2 and with no `out of date` line; with a signature over
  different bytes, step 1 exited 1 with `SHA256SUMS.sig does not verify against release_key.json;
  the manifest changed after it was signed. Regenerate the manifest, sign it again, and commit
  both`; with no key, step 1 printed `SHA256SUMS.txt covers all 5 tracked source files.` and step 2
  `Release signature: no key in this commit, or SHA256SUMS.sig verifies.`, both exit 0; with a file
  edited after the manifest was written and no key, step 1 still exited 1 with `SHA256SUMS.txt is
  out of date: Package checksum failed: main.py`. `tests.test_release_signature` covers the helper:
  it prints the heading and reason when the signature is missing and nothing when it verifies.
- (3.3.23) `Tag-Strident-Release.ps1` resolves a signed release commit instead of the commit that
  set the version, which it used to pick even after `release_key.json` shipped. The no-argument
  resolution (`Find-ReleaseCommit`) now scans the commits that touch `pcs_agent/__init__.py`,
  `release_key.json` or `SHA256SUMS.sig`, newest first, and returns the first that reports the
  version and verifies; an existing `vX.Y.Z` tag still wins, and the commit that set the version
  is returned only while no release key ships. Once the checkout ships `release_key.json` and no
  commit for the version verifies, it stops with `No commit reports version X with a matching
  SHA256SUMS.sig`, the commit and the reason, and tags and pushes nothing. Measured under
  PowerShell 7.4.6 on Linux in a scratch repository with commits A (`__version__ = "3.3.30"`, no
  key), B (same version, `release_key.json` and a rebuilt manifest, no signature), C (the signed
  manifest), D (`__version__ = "3.3.31"`, rebuilt manifest, stale signature) and E
  (documentation only): `-DryRun` with no arguments at B exited 1 with `No commit reports version
  3.3.30 with a matching SHA256SUMS.sig, so there is no signed release commit to tag: commit
  0e83957… reports 3.3.30 but SHA256SUMS.sig is missing …`; at C and at E it resolved the signed
  commit C (`c5c7d6b…`) instead of A and printed `Release signature: verified with key
  'strident-release-1' (rsa-sha256, 3072-bit modulus).`, exit 0; at D it exited 1 naming D and
  `SHA256SUMS.sig in commit 3e9b3cf… does not match SHA256SUMS.txt`; `-Version 3.3.30` at E
  resolved C again. A real run created annotated tag `v3.3.30` at C with the verified signature in
  its message, pushed it to a local bare remote, and a second run printed `Tag v3.3.30 already
  exists at c5c7d6b…` and `origin already has v3.3.30 at c5c7d6b…`. `-Commit A -DryRun` still
  accepted the unsigned commit and printed `Release signature: none`. A separate repository with
  no release key at all resolved the commit that set `__version__ = "3.3.40"` from a later
  documentation tip, printed `Release signature: none` and exited 0. Windows PowerShell 5.1 was
  not run here.
- (3.3.22) `Sign-Release.ps1 -CreateKey` creates the key only. The first-time run used to sign
  `SHA256SUMS.txt` before `release_key.json` was part of the tree, so its `Signed SHA256SUMS.txt
  into SHA256SUMS.sig with key …` line described a signature that the required
  `Verify-Manifest.cmd --write` invalidated. It now writes `release-key.private.xml` and
  `release_key.json`, prints `Nothing has been signed.` with the four commands that finish the
  first signed release, and runs no signature code at all. Measured under PowerShell 7.4.6 on
  Linux in a scratch folder holding `SHA256SUMS.txt` and one file: `-CreateKey` exited 0, wrote
  the private key and `release_key.json` (key `strident-release-1`, 3072 bits) and left no
  `SHA256SUMS.sig`, so `-Verify` immediately afterwards stopped with `SHA256SUMS.sig is missing.
  Run .\Sign-Release.ps1 first.` After `release_key.json` was added to the manifest,
  `.\Sign-Release.ps1` printed `Signed SHA256SUMS.txt into SHA256SUMS.sig with key
  strident-release-1.` and `-Verify` printed `OK: SHA256SUMS.sig matches SHA256SUMS.txt for key
  strident-release-1.`; `apply_update.check_signature` on that folder returned
  `strident-release-1`. Windows PowerShell 5.1 was not run here.
- (3.3.21) Local facts are answered from this computer, not the model or a search.
  `local_fact_request` routes `What time is it?` and `What's the time now?` to `local_time`,
  `What's today's date?` and `What day is it?` to `local_date`, which read the system clock and
  name the zone and UTC offset. `arithmetic_request` normalises `plus`, `minus`, `times`,
  `multiplied by`, `divided by`, `x`, `^`, `squared`/`cubed` and `15% of 80`, and
  `evaluate_expression` parses the result with `ast`, accepting only numbers, parentheses, unary
  signs and `+ - * / // % **` — names, calls, attributes, powers above 64, division by zero and
  results above 1e15 are refused. `convert_units` converts length, mass, volume, time and
  temperature from a factor table, refusing units of different kinds, unknown units and
  temperatures below absolute zero. Measured through `execute` with `fetch` and `Ollama` patched
  to fail: `What time is it?` → `complete | direct | It is 23:49 on Monday, 30 November 2026
  (UTC+00:00), from this computer's clock.`; `What is 17 times 23?` → `17 * 23 = 391`;
  `How many pounds is 2 kg?` → `2 kg = 4.409245 pounds`. The routing test covers ten phrasings,
  each equal to its expected tool and never `search_web`, and `live_data_request` returns None for
  every one of them. `What time is it in Tokyo?` is not answered from the local clock and keeps its
  model route.
- (3.3.20) An update no longer runs the full suite and the model diagnostic after copying.
  `apply_update.verify` installs the pinned dependencies, runs `guard_strident.py --integrity`, an
  import smoke test of `main` and the agent modules, and one headless direct command
  (`System health`) against temporary data with `QT_QPA_PLATFORM=offscreen` and no Python or Qt
  overrides from the calling shell. Measured on a copy of this tree with `.venv` linked to the
  pinned environment: `Requirement already satisfied` for all six pins, `No broken requirements
  found.`, `Verified application files: 147`, `Imported main and the agent modules.`, `Direct
  command completed: System health`. With `pcs_agent/runtime.py` replaced by `raise
  SystemExit("simulated import failure")` and that file's manifest digest updated, the integrity
  check still passed and the import check exited 1 with `simulated import failure`, which is the
  failure the CI rollback job now simulates. The full suite (`verify_app.py`) is unchanged in the
  installer and in the Linux CI job, and `Check-Strident.cmd` still reports the model.
- (3.3.20) The updater offers to close a running Strident instead of only refusing.
  `check_not_running` lists the app and diagnostic processes opened from the folder with their
  PIDs, warns that unsaved work is lost, and asks `Close it and continue the update? [y/N]`; on `y`
  it terminates them, kills survivors after a ten-second wait, re-checks and continues. The prompt
  appears only where a console can answer it, so CI and a redirected stdin stop with the PIDs
  instead. The launch guard's child process now counts as the running app, because
  `Launch-Strident.cmd` starts the window through `guard_strident.py --child` rather than
  `main.py`; a test starts such a child and finds it by PID.
- (3.3.19) A weather question is answered by `wttr.in`, not a search engine. `weather_place` in
  `pcs_agent/tools.py` recognises an explicit weather ask (`weather`, `forecast`, `rain`, `snow`,
  `humid(ity)`, `wind`, `temperature in …`) and takes the place after the last `in`/`for`/`at`/`near`,
  or from a `<place> weather` phrase, after dropping time words such as `today` or `this week`.
  `live_data_request` returns the new `weather` tool instead of `search_web`; `ToolRunner.weather`
  reads `?format=j1`, prints `nearest_area` as the resolved place with the current conditions and
  today's high and low, and refuses a place it could not resolve. Measured against the real
  endpoint from this machine: `What is the weather today in Columbia, Missouri?` routed to
  `('weather', {'place': 'Columbia, Missouri'})` and the tool answered `Weather for Columbia,
  Missouri, United States of America: Cloudy, 8°C (46°F).`, with `Resolved place: Columbia,
  Missouri, United States of America (requested: Columbia, Missouri)`, humidity 60% and today's
  high 9°C (48°F) / low -1°C (30°F). A stored payload that resolves Portland, Oregon for the same
  request reports the different place instead of presenting it as the named one, and an empty
  `nearest_area` raises the plain "did not recognise" message. `Write a weather report for my
  product`, `Explain how temperature affects glue`, `Describe the weather in a caption`, `What does
  the weather mean for my sales`, `open weather` and `What is the weather on
  https://wttr.in/Columbia,MO?` keep their previous routes.
- (3.3.19) A search with nothing usable stops. `ToolRunner.search_web` drops items whose URL is
  empty and returns `ok: False` with `No usable web results were returned for '<query>'. Nothing
  was written from the search.` instead of raising a generic endpoint error; the model loop then
  returns `needs_attention` with that sentence after one model turn instead of asking the model
  again, and the direct route's reply is the same sentence.
- (3.3.18) `verify_manifest.py` checks an installed copy. Without a git checkout it reads the shipped
  `SHA256SUMS.txt` and compares the folder with it in both directions: `installed_problems` requires
  every listed file to be present and unchanged, and `present_files` requires every shipped file on
  disk to be listed. `present_files` walks the tree and skips dot directories (`.git`, `.venv`),
  `__pycache__`, `workspace`, hidden files outside the root, and anything the packaged path policy
  does not ship. `is_checkout` runs `git rev-parse --show-toplevel` and requires the top level to be
  this folder, so a copy nested inside another repository does not borrow its file list. `--write`
  now names the checkout it needs instead of the old generic failure, and `--installed` forces the
  folder check inside a checkout. Git mode, its tracked-tree comparison and the committed-order
  regeneration are unchanged. Both modes print the mode used and check `SHA256SUMS.sig`. Measured on
  a copy of this tree with `.git` removed: `Mode: installed copy (no git checkout), so
  SHA256SUMS.txt is compared with the files in this folder.` then `SHA256SUMS.txt covers all 147
  files in this folder.`, exit 0; after one appended line it printed `checksum failed:
  pcs_agent/runtime.py` and exited 1; with a deleted `docs/verification.md`, an added
  `docs/old.md` and an added `pcs_agent/stray.py` it named all three and the changed file with exit
  1; `--write` refused with exit 1. In the checkout the same command printed `Mode: this is a git
  checkout, so the tracked file list is the reference.` and `SHA256SUMS.txt covers all 147 tracked
  source files.`
- (3.3.17) The console has one rule instead of two string comparisons. `runtime.execute` sets
  `reply_from_evidence` when `result['reply'] == evidence_reply(result['evidence'])`, and
  `coding_task.finish` sets it on its detail reply; `pcs_agent/ui.py` prints a reply only when that
  mark is absent and nothing was streamed, so a reply that restates tool output is shown once, in
  the task pane. The `summary` comparison and the `shown_tool_replies` list added in 3.3.15 are
  removed. Measured through `execute` and `ConsoleWindow.on_event`: `open notepad and open
  calculator` used to print `Launcher accepted` four times (two tool lines plus both bodies again in
  the joined reply) and now prints it twice, once per tool line, followed by `COMPLETE: Completed
  2/2 direct steps.`; a search still prints its titles, snippets and URLs once; a `/testcode` run
  still prints three tool lines and the final status with its path and test output in the pane.
- (3.3.16) A successful coding run keeps its detail in one place. `pcs_agent/ui.py` skips the extra formatted
  body for `CODING_TOOLS` (`sandbox_status`, `coding_write`, `coding_validation`, `sandbox_tests`,
  `coding_error`) and does not print a reply for a task that reported one of them, so the console
  shows one line per tool and the final status; the reply from `coding_task.finish` still carries the
  saved path and test output, which the task pane renders above `TOOL EVIDENCE`. Replaying a real
  `/testcode` run with a mocked sandbox through `ConsoleWindow.on_event` prints `sandbox_status`,
  `coding_write`, `sandbox_tests` and `COMPLETE: Tests passed` only, with no `Ran 1 test` output and
  no revision path in the console, both present in the pane. `result['evidence']` is unchanged, and
  search, read and content tools keep printing their formatted bodies.
- A routed failure is printed once in the console. `coding_task.finish` (`pcs_agent/coding.py`) now
  builds the reply only from evidence detail that is not the overall summary, so a failure whose
  only evidence is the error itself returns an empty reply; the console (`pcs_agent/ui.py`) skips a
  tool body or a reply that repeats the sentence it already printed as `name: summary` or as the
  final status. Replaying a real `/code` run with Docker absent through `ConsoleWindow.on_event`
  now prints exactly `[t1] coding_error: Docker is missing...` and `[t1] NEEDS ATTENTION: Docker is
  missing...`, where the same sentence previously appeared three times. `result['evidence']` still
  holds the `coding_error` entry with its `ok` flag and summary, and the task pane still renders
  the tool evidence.
- `live_data_request` (`pcs_agent/tools.py`) routes a question that needs current facts to the web
  tools instead of the text-only model route. It matches weather, forecast, temperature, news,
  prices and scores, requires question form, skips writing and teaching phrasings, and returns a
  `search_web` call with a cleaned query — or a `read_web` call when the question names a URL. It
  runs through `direct_plan`, so the task log reports `Route: direct. Ollama will not be called.`
  and the reply is the retrieved titles, snippets and URLs from `format_search_results` rather than
  model text. Measured locally: `What is the weather today in Columbia, Missouri?` becomes
  `search_web(query="weather today in Columbia, Missouri")`, `Strident what is the temp in
  columbia, missouri?` becomes `search_web(query="temp in columbia, missouri")`, and `What is the
  weather on https://wttr.in/Columbia,MO?` becomes `read_web("https://wttr.in/Columbia,MO")`.
  Writing and conversation are unchanged: `Write a weather report for my product`, `Draft a news
  release for my store`, `Explain how temperature affects glue`, `Describe the weather in a
  caption`, `Write a blog post about today's prices`, `What does the weather mean for my sales`,
  `Hello Strident`, `How are you?` and `What is 2+2?` all return no direct command, and `open
  weather` still opens a registered app. The unit tests replace `ToolRunner.search_web` with
  recorded results; a real search was also run here against the shipped provider (Bing RSS):
  `weather today in Columbia, Missouri` returned six live results, but their titles were the
  searcher's own location (Bristol, CT) rather than Columbia, and `weather Denver, Colorado` did
  the same, while `weather Columbia, Missouri` and `weather Seattle, Washington` returned the
  named city. The provider localizes some weather queries by IP, so the route guarantees a real
  search and real evidence, not that the provider ranks the named city first. `read
  https://wttr.in/<place>` gives a city-specific answer through `read_web`.
- The Task Console's Website, Coding and Agent teams pages are wrapped in a `QScrollArea`
  (`pcs_agent/ui.py: scrollable`, shared with Store and Memory) instead of being added to the page
  stack directly. Added directly, the page was cut off at the bottom of the window because nothing
  could scroll: rebuilt without the scroll area at 1000×680, the Agent teams page kept 628×897 in
  the 518×283 page area, with `Add bot`, `Move up` and `Update selected bot` below the visible
  region. After the change each page keeps its own minimum size (254, 488 and 405 px wide, 355, 346
  and 781 px high), the scroll area covers the rest (a 401 px vertical range on Agent teams at
  1440×880, 616 px at 1000×680, and 119 px on Website at 1000×680), and no page shows a horizontal
  scrollbar at either window size. `tests/test_ui.py` fails when one of those three pages is not a
  scroll area or is smaller than its own minimum size.
- `Store.audit` now probes the checkout link (`checkout_probe`, eight-second bound) and records
  `status`, `final_url`, `content_type` and a browser-challenge flag. An error, a timeout or an
  HTTP status of 400 or above fails the audit, which blocks `Export listing`; a 200-399 answer is
  reported as a responding page with the purchase still unverified, and a challenge is reported as
  unread. Redirects reuse `tools.validate_target`, so only public addresses are fetched. Instagram
  cards now come from the local image service (`content.image_art` → `images.request`, 640×800, no
  text in the prompt or on the image, 120 s bound) and fall back to the deterministic gradient, with
  the reason reported; user-supplied art is never replaced. Model rewrites pass a deterministic
  publication ledger: `Store.record_published` writes `published_url`/`recorded_utc` into the same
  `state.json` the queue reads, so a recorded post stops being READY and the queue drains; unknown IDs
  and non-public URLs are refused without writing. Also a tagged checkout link (`content.tracked_link`): `utm_source=instagram|youtube|website`,
  `utm_medium=social|listing`, `utm_campaign=<product-id>`, with any existing UTM replaced and the
  record left plain; the exported listing page and `links.json` both show the tagged link. Model
  rewrites pass a deterministic claim guard (`content.numbers_in` / `claim_problems`): numbers, prices, percentages and page
  counts in the answer must exist in the product record or the draft template, a first violation
  is sent back once with the numbers named, and a second one uses the template and reports why. Probe 400+
  and connection failures were checked against a local server; the site's own host answers 200 with
  its anti-bot challenge for both a real and a made-up path, so there a challenge is all the audit
  can report, and that limit is stated in the README.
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
- The build reports 3.3.17 in `pcs_agent/__init__.py`, CHANGELOG.md, README.md and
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
  and both CI manifest steps, which name the signature rather than a stale manifest, so it cannot
  land unsigned. No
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

## Checks run for 3.3.18

| Check | Result |
| --- | --- |
| Named-site routing: `RoutingTests.test_named_sites_open_their_real_url`, `RoutingTests.test_unknown_names_still_need_registration`, `ToolTests.test_open_app_named_site_uses_default_browser`, `ToolTests.test_registered_app_wins_over_site_name` | 4 passed |
| `tests.test_core` (routing, tools, runtime, inventory, including the local facts that route to the clock, calculator and converter with no search or model, the calculator's refusal of names, calls, huge powers, division by zero and huge results, unit conversion of length, mass and temperature with its same-kind, unknown-unit and absolute-zero refusals, the system-clock summaries, the weather questions that route to the weather endpoint with the place they name, the live-data questions that stay with `search_web` or `read_web`, the weather tool's resolved place, its different-place warning and its unresolved-place refusal, the writing, conversation and `open weather` cases that stay text-only, and a marked evidence reply for a two-step direct command) | 50 passed |
| `tests.test_version` (version format, newest CHANGELOG entry, uniqueness/order, README heading, START-HERE banner, the tag README names for the current release, and no other tag, `__version__` quote or verification record pinned in `README.md`) | 7 passed |
| `tests.test_store` (PDF evidence and page mismatch, export escaping and fresh folders, symlinked export folder refused, native Instagram queue and holds with no script run, cross-post paths refused, JSON import dedupe and rollback, parallel writes, checkout 404 and unreachable link fail the audit and block export, browser challenge recorded without claiming a sale, probe records status/final URL/content type against a local server, spawned audit and history survive restart, the exported listing carries the website tags and `links.json` while the record stays plain, recording a published post writes `state.json` and drains the queue, unknown posts and private or non-URL links are refused without a write, a replacement URL keeps other records and names the URL it replaced, and the command and tool both route, and preparing refuses a wide card and a 31-hashtag caption while a 1080x1350 card passes with its measured dimensions, releasing a hold writes `released_at` and `release_note` and turns the post READY (repeating it is idempotent), unknown posts, posts not on hold and published posts are refused without a write, and the release command, tool and Store button route, a probe that cannot even run (a blocked or unresolvable address) is recorded as an issue with its reason rather than aborting the audit, and the spawned audit runs the real probe outside the test process) | 30 passed |
| `tests.test_verify_manifest` (committed order, insertion, removal, checksum/missing/extra, untracked-file reporting, parse rejection, installed mode accepting a matching folder, naming altered/missing/unlisted files, ignoring history, caches and working data, `main` passing and failing without git, `--write` refused with no checkout) | 12 passed |
| `tests.test_install_update` (in-place update preserving settings and database, removal of files the new manifest drops, rollback restoring files and dependency versions, model diagnostic, post-copy checks are integrity/imports/one direct command with no suite or model diagnostic, a running app closed only after agreement, scripted runs never prompting, and the launch guard's child detected as the running app) | 21 passed, with `psutil` installed |
| `tests.test_release_signature` (signed package accepted, manifest changed after signing refused, another key refused, unsigned package refused while a key is installed, weak 512-bit key refused, delegation to the installed updater, and the `verify_manifest.py` gate: key without a signature, stale signature, weak committed key) | 17 passed, with a 2048-bit test key |
| `tests.test_content` (Instagram draft is READY and prepares for upload, rerun keeps an edited caption and a hold, long descriptions trimmed to 2,200 characters, YouTube pack inside the workspace and within field limits, missing folder and foreign manifest refused, direct commands and schemas, card is a valid PNG, model rewrite used and capped, model failure and unselected model fall back to the template, rewritten caption keeps `caption.previous.txt`, YouTube rewrite keeps chapters, link and limit, unknown rewrite value refused, generated art replaces the placeholder, unavailable image service keeps the gradient with its reason, user art kept and the service not called, `image_art` uses `/sdapi/v1/txt2img` at 640×800 with no-text prompts, an invented page count is sent back once and the clean answer is kept, a second violation falls back to the template, numbers and prices from the record are allowed, a page count in words is checked, and the YouTube description falls back with its reason, channel links differ per channel with old UTMs replaced, drafts and `instagram_prepare` hand over the Instagram tags, a rewrite keeps exactly one tagged link, a plain link in a rewrite is upgraded, and the YouTube pack carries its own tags, the Instagram pre-flight checks: a real card and caption pass with their counts, a wrong aspect ratio, a non-JPEG/PNG file, a file over 8 MB, an unreadable image, an over-long caption, 31 hashtags and an empty media list are refused, six hashtags are a note, a carousel with mixed ratios is refused as it would be cropped, PNG and JPEG headers are read, and generated drafts report the checks) | 33 passed |
| `tests.test_ui` (native console renders, setup banner only without a model, navigation, evidence survives cancel, clear finished, search links in commands and results, no duplicate direct reply, settings defaults, GUI to worker flow, store form to spawned PDF audit, memory review changes model context, the six Store page draft and queue buttons submit commands the parser routes and narrow to the selected product, the record button refuses a blank ID or a non-public link before submitting, and the Website, Coding and Agent teams pages are scroll areas at 1000×680, each at least its own minimum size, a routed `coding_error` failure prints one log line plus the final status while its evidence entry stays, and a successful `sandbox_status`/`coding_write`/`sandbox_tests` run keeps its path and test output in the pane instead of the console, a two-step marked reply is not printed after its tool lines, and an unmarked model reply is still printed) | 18 passed, offscreen Qt with the pinned `requirements.txt` versions |
| `tests.test_compliance` (explicit commands bypass an unavailable model, target selection, route visible before model, negated requests not treated as tasks, local addresses refused, blocked website keeps the product audit, bounded batches, no fabricated completion, report write failures and symlinked reports, native UI to spawned worker to saved evidence) | 14 passed |
| `tests.test_search_results` (direct search evidence without a model, a live-data question answered by `search_web` with no Ollama call, a weather question answered by the weather endpoint with the place it names, an empty search reported without a model, the model loop stopping after one turn on a search with nothing usable, saved-evidence follow-up, copied completion follow-up, no saved search, internet check) | 9 passed |
| Full suite, `python -m unittest discover -s tests` in a venv built from `requirements.txt` (Qt system libraries extracted locally without root, `QT_QPA_PLATFORM=offscreen`) | 386 tests, OK, 1 skipped |
| `tests/tag_signature_smoke.ps1` (unsigned commit allowed and recorded, key without a signature refused, signature over other bytes refused, matching signature accepted, dry run reports it) | 5 cases passed under PowerShell 7.4.6 on Linux |
| `windows-update` CI job (builds a v3.3.9 installation, applies this package with `Apply-Strident-Update.cmd`, checks the dropped files are pruned and `guard_strident.py --check` passes, then copies a package whose `pcs_agent/runtime.py` raises on import with a changed `pyaes` pin and checks the rollback restores every file and the previous `pyaes` version) | not run in this session; the job runs on every push |
| Manifest in a checkout: `verify_manifest.py` | "Mode: this is a git checkout…", "covers all 147 tracked source files", no missing, extra or mismatched entries |
| Manifest in an installed copy: the same command on a copy of this tree with `.git` removed | "Mode: installed copy (no git checkout)…", "covers all 147 files in this folder", exit 0; one changed byte, one deleted file, `docs/old.md` and `pcs_agent/stray.py` each named with exit 1; `--write` refused with exit 1 |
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

- **A machine prepared like a user's PC.** The suite does run here: a venv built from the pinned
  `requirements.txt`, with the Qt system libraries extracted from distro packages into a local
  directory because this environment has no root. That is enough for the offscreen Qt tests, but it
  is not the packaged Windows install; the `verify` workflow's `ubuntu-latest` run and the real PC
  remain the evidence for that. Installed packages for the CI job are the six pinned requirements
  plus `libegl1 libopengl0 libxkbcommon0 libgl1 libfontconfig1`.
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
  Signature checking was exercised with test keys created for the tests; `Sign-Release.ps1`
  `-CreateKey`, the signing run and `-Verify` were run under PowerShell 7.4.6 on Linux in a
  scratch folder, but no release key exists on the release PC, Windows PowerShell 5.1 was not
  run here, and no release has been signed.
- **The tag**: `v3.3.25` does not exist yet. It is created and pushed by running
  `Tag-Strident-Release.ps1` in a checkout where you can push.

## Reproduce these checks

```powershell
.\.venv\Scripts\python.exe verify_app.py
.\.venv\Scripts\python.exe -I guard_strident.py --check
.\.venv\Scripts\python.exe verify_manifest.py
.\.venv\Scripts\python.exe verify_manifest.py --installed
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

On a machine where the package `.venv` exists, `python -m unittest discover -s tests -v` from the
package folder runs everything above; live-model tests skip unless `STRIDENT_LIVE_OLLAMA=1` is
set, and the Mac launcher test skips on Windows.
