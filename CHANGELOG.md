# Changelog

Release history for the Strident.AI desktop application. The installed build identifies
itself with `pcs_agent.__version__`; the console title, the task log, `apply_update.py`
and Check-Strident (`diagnose_install.py`) all read that constant. The newest entry below
must match it — `tests/test_version.py` fails the build when they disagree — and each
release is tagged `v<version>` in Git.

## [3.3.44] - 2026-12-03

- A request to speed up this computer is answered from measurements instead of the model, so a slow
  CPU cannot turn it into a multi-minute wait or a timeout. `direct_command` recognises `help
  optimize this device so you are able to function better`, `optimize my PC`, `make this computer
  faster`, `help this device run better` and `Make Strident run faster`, and routes them to the new
  `device_advice` tool. It reports the operating system, physical and logical core count, peak MHz,
  total and available memory, free disk in the settings folder, the selected model and the settings
  that govern a run, then names only the settings that do not fit those measurements: inference
  threads below the logical core count, `keep_alive` of `0` or `30s`, a context below 2,048 tokens,
  more than 512 output tokens on four or fewer logical cores, a task ceiling not longer than the
  first-response wait, and under 4 GB of available memory. It makes no network request, changes
  nothing and constructs no model client. The route requires a device noun, so `optimize my website
  copy` and `Write a blog post about optimizing this computer` keep the writing route. Measured on
  this computer through `execute` with `pcs_agent.runtime.Ollama` patched to raise: status
  `complete`, route `direct`, tool `device_advice`, and a reply naming the measured core count,
  memory and free disk. The same sentence took 80.2 s through `qwen3:0.6b` and failed at 240 s with
  `qwen3.5:2b`; this route answers in under a second. Covered by
  `tests.test_core.RoutingTests.test_device_optimization_requests_take_the_measured_route`,
  `tests.test_core.RuntimeTests.test_device_advice_never_calls_ollama` and
  `test_device_advice_names_settings_that_do_not_fit_this_computer`.

- Offline voice input and speech output use only local Windows speech components (`System.Speech`).
  **Start voice input** starts local microphone dictation and becomes **Stop voice input** while
  listening; recognized text is added to the command field. **Speak reply** reads the latest reply
  aloud, and the new `speak_replies` setting (default off) reads completed replies automatically.
  No cloud voice service is used, and no microphone is active until you start voice input.
- A new `work_offline` setting adds **Work offline (local only)** to Settings. When it is on, the
  console shows a `LOCAL ONLY` status and web tools (`search_web`, `read_web`, `check_web`, `weather`,
  browser handoff, website checks, checkout-link audit, checkout-probing listing export, Gumroad
  sync and the compliance route) are blocked with a clear message pointing to Settings.
  The browser and phone console Settings page has the same toggle, shows the same `LOCAL ONLY`
  status, and returns the same blocked-tool message. Local tools, files, drafts, memory and the
  local Ollama model keep working.

## [3.3.43] - 2026-12-03

- The pinned PDF reader moves from pypdf 6.21.1 to 6.21.4, which clears all ten open high-severity
  advisories (GHSA-6c7f-9265-g8fw, GHSA-jr96-gvgh-j3r4, GHSA-gmh7-3g9r-mjh5, GHSA-x3rh-gjgm-fmqc,
  GHSA-62m5-6wh8-28x7, GHSA-4vqv-7265-gm2w, GHSA-42gh-23hr-vphw, GHSA-mfr5-77xh-9j7h,
  GHSA-cggf-277g-3q54, GHSA-5849-834g-hvw5). Each described a malformed-PDF loop or memory blowup
  in the page-count audit on the Store page. The third-party notices, the bundled 6.21.4 license
  text and `docs/dependency-audit.json` carry the new pin.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.43.

## [3.3.42] - 2026-12-03

- The ZIP-preview guard message no longer claims Windows extracted only the one file. The same
  missing-companion state also occurs when a single `.cmd` is copied out of an extracted folder, so
  each of the five wrappers now says the folder is not a complete Strident folder, names the missing
  file, and tells the user to extract the whole ZIP and run the right command there. The guard and
  its test are shorter: the test drops the redundant "no PowerShell/Python error" assertions and
  the manual cleanup, and uses `subTest` so a failure names the wrapper.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.42.

## [3.3.41] - 2026-12-03

- The ZIP-preview guard covers every Windows launcher. `Launch-Strident.cmd` reported a missing
  environment and told the user to run `Recover-Strident.cmd` when it was started from inside the
  downloaded ZIP, where Windows extracts only that one file; `Apply-Strident-Update.cmd` handed the
  missing `apply_update.py` to `py`, which printed a Python error. Both now check for
  `guard_strident.py` / `apply_update.py` beside themselves first, say that the whole ZIP must be
  extracted, and exit 1 without starting Python. `Launch-Strident.cmd` keeps its
  `Recover-Strident.cmd` message for a real installation whose `.venv` is missing.
  `tests.test_launcher_wrappers` covers all five wrappers and fails one that starts its companion
  before the guard.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.41.

## [3.3.40] - 2026-12-03

- A launcher `.cmd` started from inside the downloaded ZIP now says to extract the package
  instead of failing in PowerShell. Double-clicking `Create-Desktop-Shortcut.cmd` in the Explorer
  ZIP preview made Windows extract only that one file to `%TEMP%`, so its sibling
  `Create-Desktop-Shortcut.ps1` was absent and PowerShell printed `The argument ... to the -File
  parameter does not exist`, after which the command paused with nothing useful. The same applied
  to `Install-Strident.cmd` and `Recover-Strident.cmd`. Each now checks for its `.ps1` beside itself
  before starting PowerShell and prints that the whole ZIP must be extracted, then exits 1.
  `tests.test_launcher_wrappers` runs every wrapper alone in an empty folder and asserts that
  message and exit code, and that the guard precedes the PowerShell call.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.40.

## [3.3.39] - 2026-12-03

- The integrity check names a tracked file that `SHA256SUMS.txt` does not list instead of
  skipping it. `verify_manifest.tracked_files` returned only the paths
  `apply_update.shipped_file` accepted, so the three `.cpgz` launcher archives committed at the
  repository root were tracked, shipped in the checkout, and absent from the manifest without a
  word from `Verify-Manifest.cmd` or CI. Those archives are removed, and
  `verify_manifest.problems` now compares the manifest with every tracked path except the
  manifest, its signature and the repository's own hidden paths (`.github/`, `.devcontainer/`,
  `.gitattributes`). A tracked path the package cannot ship is reported as `tracked but not
  listed: <path> (the package does not ship this path; remove it from git)`, and `--write` still
  will not list it, so the fix is to untrack it. The `manifest` CI step uses the same
  `tracked_files`/`manifest_names` helpers, so it cannot drift from the local check.
  `tests.test_verify_manifest` covers the tracked archive, the repository-only paths, and
  `--write` leaving the stray path out while reporting it.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.39.

## [3.3.38] - 2026-12-03

- Release signing is live. `Sign-Release.ps1 -CreateKey` created the 3072-bit release key on this
  computer; the public half ships as `release_key.json` and the manifest's detached signature as
  `SHA256SUMS.sig`. Because a key now ships, `apply_update.check_signature` and
  `verify_manifest.signature_problems` refuse a download whose `SHA256SUMS.txt` changed after it was
  signed, and a download with no signature at all, before any file is copied; `Verify-Manifest.cmd`
  and both `manifest` CI steps print that as a signature problem instead of a stale manifest. Until
  this release no key existed, so every package was accepted unsigned and that check never ran on a
  shipped package.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.38, and `v3.3.38` is the first signed release tag.

## [3.3.37] - 2026-12-02

- `Tag-Strident-Release.ps1` with no `-Commit` now searches fetched refs as well as HEAD when it
  resolves the release commit. The script printed `fetching origin...` and then ran
  `git log --format=%H -- pcs_agent/__init__.py ...`, which walks only HEAD; in an installed copy
  whose working files report the new version but whose HEAD is an older commit, a successful fetch
  still ended in `Could not find a commit that reports __version__ = "..."`. The search is now
  `git log --all HEAD`, so `origin/strident.ai` participates. The no-argument fetch retry now also
  stops with `git fetch <remote> failed` when the fetch fails, instead of silently reporting that
  the commit is missing. `tests/test_release_tag_flow.py` builds a bare remote, pushes a 3.3.31
  commit, copies an installed checkout whose HEAD and remote-tracking ref still point at the 3.3.30
  commit, and runs the script there with no `-Commit`; the script's own fetch must reveal the
  release commit, and the test asserts it was tagged and pushed to the remote.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.37.

## [3.3.36] - 2026-12-02

- `Apply-Strident-Update` now checks the desktop shortcut after a successful update instead of
  leaving the previous copy's shortcut in place. `ensure_desktop_shortcut` in `apply_update.py`
  reads `Strident.AI.lnk` from the signed-in user's desktop (through Windows `DesktopDirectory`, so
  a OneDrive-redirected desktop is included), takes the installation folder from the
  `Launch-Strident.cmd` path in the shortcut's arguments (falling back to its working directory),
  and compares the resolved folders. When the shortcut still names another copy it prints both
  folders and asks `Point the desktop shortcut at the updated folder? [Y/n]`; yes runs the updated
  folder's `Create-Desktop-Shortcut.ps1`, no prints the `Create-Desktop-Shortcut.cmd` command. A
  missing shortcut is offered the same way. A scripted update (redirected stdin, CI) never prompts
  and prints the command, and a failed read or write leaves the completed update alone. The check
  runs on the downloaded updater and again after the installed-updater delegation path returns
  zero; non-Windows updates skip it. Covered by six cases in
  `tests.test_install_update.InstallationTests`.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.36.

## [3.3.35] - 2026-12-02

- The compliance route no longer solves a host's browser cookie challenge. 3.3.28 passed
  `browser_cookie=same_origin(url, config['store_url'])` in `pcs_agent/compliance.py`, so a gated
  Settings website could be read during a compliance check, but that made the evidence route
  replay the host's JavaScript challenge even though `docs/compliance-checks.md` says it uses no
  browser-cookie bypass. The compliance check passes `browser_cookie=False` again and the
  challenge remains a blocker. `same_origin` is unchanged in the direct tools: `Check my website`,
  `Check my website for broken links` and `read <url>` still solve the configured site's challenge.
  The blocker message now names those routes instead of Settings alone: `This host requires a
  browser cookie. Use Check my website for the site in Settings or read <url> to read it directly;
  the compliance check does not use browser cookies.` Replaces the 3.3.28 tests with
  `tests.test_compliance.ComplianceTests.test_compliance_route_never_uses_a_browser_cookie` and
  `test_cookie_blocker_names_the_direct_routes`.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.35.

## [3.3.34] - 2026-12-02

- The build notice compares the same folder through its platform aliases. 3.3.33 resolved the
  running folder but compared the shortcut's path as text, so a Windows shortcut written with an
  8.3 short name (`C:\Users\RUNNER~1\…` against the running `C:\Users\runneradmin\…`) and the
  macOS `/var` → `/private/var` alias made the shortcut's own folder look like a different copy.
  The first `windows-latest` full-suite run added in 3.3.33 failed
  `tests.test_build_notice.BuildNoticeTests.test_launch_from_the_shortcut_folder_is_silent` for
  exactly that, which is the class of platform failure that CI change is meant to catch;
  `same_folder` in `guard_strident.py` now resolves both sides before comparing.
- `Tag-Strident-Release.ps1` completes its no-argument dry run under Windows PowerShell 5.1
  again. `Test-CheckoutShipsKey` asked `git cat-file -e` for a `release_key.json` this unsigned
  checkout does not have; git 2.56 writes a fatal line there, and `$ErrorActionPreference = 'Stop'`
  in the CI step turns that line into a terminating error in 5.1, so the step stopped with
  `fatal: path 'release_key.json' does not exist in 'HEAD'`. It now asks `git ls-tree`, which exits
  0 with no output when the path is absent; the PowerShell 7 dry run is unchanged. Covered by the
  existing Windows CI step and by running the dry run under Windows PowerShell 5.1 on this
  computer.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.34.

## [3.3.33] - 2026-12-02

- Starting Strident from a folder other than the desktop shortcut's target now says so.
  `guard_strident.py` compared nothing with the shortcut, so a launch from an extracted copy left
  only the task-log header to reveal the build and folder, and an older Downloads extraction was
  still being opened after the shortcut had been recreated. The launch guard now reads
  `Strident.AI.lnk` from the signed-in user's desktop (including a desktop redirected to OneDrive)
  through `SHGetKnownFolderPath`, takes the `Launch-Strident.cmd` path from the shortcut's UTF-16LE
  arguments, and compares that folder with the running folder. When they differ it prints a
  `BUILD NOTICE` naming the running build and folder and the installed build, folder and shortcut,
  then says whether this copy is older, newer or the same build. The notice is also written to the
  startup log and is produced before the integrity check, so a copy whose manifest no longer
  matches still reports itself; starting the shortcut's own folder prints nothing. Covered by
  `tests.test_build_notice` and checked against the real desktop shortcut, a second extraction and
  the installed copy on this computer.
- CI runs the full unit suite on `windows-latest` instead of only `test_entrypoint.py`. The
  dedicated suite step was gated to Linux, so the Windows-only failures fixed in 3.3.31 were named
  by `Install-Strident.cmd` rather than by the job that gates a push. That step now runs on every
  matrix runner, with the native Windows Qt platform for the entrypoint test and the rest of the
  suite offscreen; the Windows entrypoint-only step is removed because the suite runs it. The job
  also keeps the installer-equivalent `verify_app.py` check.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.33.

## [3.3.32] - 2026-12-02

- A typed tool name takes its direct route. `system_health` matched no direct command, so the
  request was classified as writing, no tools were offered, and it could only end in the Ollama
  timeout reported from a 3.3.27 console while the CPU/memory tool needed no model at all. The
  direct checks now recognize `system_health` and `/system_health` beside `System health`.
- A wake word after an app name is not part of the app. `open notepad strident` looked up an app
  named `notepad strident` and ended `NEEDS ATTENTION`, while `strident open notepad` has worked
  since 3.3.29. `open_app` now removes one trailing wake word, the same rule `clean_place` already
  used for a weather place; an app actually named `Strident` is still looked up by that name, a
  registered app with the same name still wins, and a command with a second action still goes to
  the model.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.32.

## [3.3.31] - 2026-12-02

- `Install-Strident.ps1` verifies a build by running the whole suite, and on Windows five tests
  failed for reasons of the platform rather than the app, so the installer reported
  `Verification failed. Do not replace the existing installation.` after a good install. The
  caption handoff read `caption.txt` as raw bytes, so a file the app had written with Windows line
  endings came back with `\r\n` while the same file read as text had `\n`; `text_file` in
  `pcs_agent/store.py` now returns one line ending. Two tests spelled the temporary root from the
  upper-case `TEMP` variable and compared it with the app's resolved canonical path, so they now
  resolve the root they create. The launch-guard test left its child holding the folder as its
  working directory past `tearDown`, which runs before `addCleanup`, so the temporary folder could
  not be removed (`WinError 32`); the test now kills and waits for the child in a `finally`. The
  coding-cancel test allowed two seconds between queue events, which a cold child start can exceed
  on Windows; it now waits against one 20-second deadline. Every assertion is unchanged, and the
  full suite passes on Windows, so the installer's verification step succeeds.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.31.

## [3.3.30] - 2026-12-01

- A grounded marketing write is answered as writing, whatever the page it quotes contains. The
  marketing route composes one prompt from the page and product facts and passes it back through
  `_execute`; that prompt starts with `Write …`, but its quoted page text carries side-effect verbs
  (`View & buy`, `Download`, `Save the draft`, a product title such as `Record and save the draft
  pack`), so `explicit_action` classified the writing step as an action request. The step then
  offered tools, the model answered without calling one, and the run ended `needs_attention` with
  `No action was performed: this model does not advertise tool support` while the marketing text sat
  unused in the reply. `_execute` accepts `force_text=True` and the marketing route passes it, so the
  step uses the writing prompt, offers no tools, and a reply returns `complete` with the marketing
  summary. Untrusted page text can no longer select tools for the follow-up step. Measured on the
  live `https://promptcopystudio.42web.io` page; covered by
  `tests.test_repair.ModelRoutingTests.test_marketing_write_stays_text_only_whatever_the_page_says`.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.30.

## [3.3.29] - 2026-12-01

- A command that begins with the wake word takes the direct route. `Strident open Notepad` matched
  neither the polite-prefix rewrite nor the verb at the start of `direct_command`, so it went to the
  selected model and sat in `Requesting qwen3.5:2b from Ollama` for a task the app answers without
  inference. `WAKE_PREFIX` in `pcs_agent/tools.py` now removes one leading `Strident`/`Strident.AI`
  (optionally after `hey`, `ok` or `okay`, with any comma, colon or semicolon) before the
  direct-command checks, so the request reaches `open_app` and the task log reports that Ollama was
  not called. A later mention of the name is untouched, `Open Strident` still opens an app by that
  name, and a command with a second action still goes to the model. Covered by
  `tests.test_core.RoutingTests.test_wake_word_prefix_keeps_direct_commands_direct`.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.29.

## [3.3.28] - 2026-12-01

- A compliance check reads the website in Settings even when that host gates non-browser clients.
  `pcs_agent/compliance.py` passed `browser_cookie=False` unconditionally, so
  `check my website … for compliance` answered `This host requires a browser cookie` on a host whose
  page `Check my website` had just read: the direct route solves that host's cookie challenge, the
  compliance route never did. `same_origin` in `pcs_agent/tools.py` compares scheme, host and port
  instead of the exact URL string, and the compliance check now solves the challenge only when the
  inspected address is the Website URL in Settings. Any other host's challenge stays a blocker,
  which preserves the rule the compliance route already had. The same comparison replaces the
  exact-string test in `ToolRunner.website_audit`, `website_links` and `read_web`, so a Settings URL
  written with a trailing slash or a path no longer loses its host cookie. Covered by
  `tests.test_compliance.ComplianceTests.test_configured_site_may_solve_its_cookie_challenge`,
  `test_another_hosts_cookie_challenge_stays_a_blocker` and
  `tests.test_core.ToolTests.test_website_audit_solves_the_host_cookie_only_for_the_configured_site`.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.28.

## [3.3.27] - 2026-12-01

- A marketing-content request that names your website is answered from the site and your saved
  product records. A request such as `write marketing content for my website`, `create a launch post
  for my site` or `write sales copy for https://…` starts with a writing verb and a marketing term,
  so it took the text-only model route with no site facts; a model given nothing to read called the
  live site inactive. `marketing_site_request` in `pcs_agent/content.py` now recognises that request
  and returns the website it names — an explicit URL, a bare domain, or the Website URL in Settings —
  and `runtime.execute` fetches that page with `website_audit` and reads the saved records with
  `store_products` before any text is written. The writing prompt receives the page title,
  description, source findings and page text plus each product's title, description and checkout
  link, and is told the page answered, not to claim the site is inactive, unavailable or empty, and
  not to invent products, prices, benefits or links. A page that cannot be read stops the task with
  the check's own message and writes nothing. `write website copy for the homepage` names no site
  and keeps its text-only route, as do the app's own internal writing prompts.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.27.

## [3.3.26] - 2026-12-01

- A weather question drops a trailing wake word from the place. `clean_place` in
  `pcs_agent/tools.py` removed a leading `Strident`/`Strident.AI` address through `POLITE_PREFIX` but
  nothing at the end, so `what is the current temp in columbia, missouri strident?` asked `wttr.in`
  for `columbia, missouri strident` — the name that endpoint answers with HTTP 500 `location not
  found`. `clean_place` now removes a trailing exact `Strident` or `Strident.AI`, with the separator
  before it and an optional closing period, so the same question asks for `columbia, missouri` and
  answers for Columbia, Missouri. A place that is only `Strident` becomes no place at all, which is
  the existing path that uses the location this connection resolves and says so. Covered by
  `tests.test_core.RoutingTests.test_weather_place_drops_a_trailing_wake_word`.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.26.

## [3.3.25] - 2026-12-01

- The weather tool names a place the endpoint cannot resolve. `wttr.in` answers HTTP 500 with
  `location not found` when it cannot resolve a name, and `ToolRunner.weather` let that through, so
  `what is the current temp in columbia, missouri stirdent?` ended as `weather: HTTP Error 500:
  Internal Server Error` and `NEEDS ATTENTION` with no place and no next step. `weather` now catches
  the HTTP error, reads the endpoint's short body and reports `The weather endpoint does not
  recognise 'columbia, missouri stirdent'. Type a city and region, for example Weather in Columbia,
  Missouri.`; any other status is reported with its number (`The weather endpoint returned HTTP 503
  for '<place>'`), and a connection failure says the request did not complete. No weather is
  invented in either case.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.25.

## [3.3.24] - 2026-12-01

- The first CI manifest step names a release-signature problem as one. `apply_update.manifest_files`
  verifies `SHA256SUMS.sig` with the checksums, so a missing, stale or unusable signature reached
  that step's `ValueError` handler and was reported as `SHA256SUMS.txt is out of date:` — pointing
  at a manifest that already matched the tracked tree. That step now prints the same block as the
  dedicated signature step, `This commit ships release_key.json, so SHA256SUMS.txt must carry a
  matching SHA256SUMS.sig:` with the reason, and keeps `SHA256SUMS.txt is out of date:` for a
  manifest that really drifts. Both steps print it through the new
  `verify_manifest.report_signature_problems`, so their wording cannot drift apart again.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.24.

## [3.3.23] - 2026-12-01

- `Tag-Strident-Release.ps1` resolves a signed release commit instead of the commit that set the
  version. Once `release_key.json` ships, the version's own commit carries no key, so the
  no-argument run tagged that earlier commit and recorded `Release signature: none` while a later
  commit for the same version carried the key and a matching `SHA256SUMS.sig`. `Find-ReleaseCommit`
  now scans the commits that touch `pcs_agent/__init__.py`, `release_key.json` or
  `SHA256SUMS.sig`, newest first, and takes the first that reports the version and verifies
  through `Test-ReleaseSignature`; an existing `vX.Y.Z` tag still wins, and the commit that set
  the version is used only while no release key ships, which keeps unsigned releases working
  before the first key. When the checkout ships `release_key.json` and no commit for the version
  verifies, the script stops with `No commit reports version X with a matching SHA256SUMS.sig`,
  names the commit it found and why its signature failed, and creates and pushes nothing. A
  `-Commit <sha>` run is unchanged and still tags the commit named, recording its signature
  result.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.23.

## [3.3.22] - 2026-12-01

- `Sign-Release.ps1 -CreateKey` creates the key and writes `release_key.json`, and signs nothing.
  It used to sign `SHA256SUMS.txt` before `release_key.json` was a shipped file, so it printed
  `Signed SHA256SUMS.txt into SHA256SUMS.sig with key strident-release-1.` for a signature that
  the required `Verify-Manifest.cmd --write` then invalidated; that first signature could never
  verify. The script now says `Nothing has been signed.` and prints the four commands that finish
  the first signed release: `git add release_key.json`, `Verify-Manifest.cmd --write`,
  `Sign-Release.ps1`, `Sign-Release.ps1 -Verify`. Signing and `-Verify` are unchanged, and
  `-CreateKey` still refuses to overwrite an existing private key.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.22.

## [3.3.21] - 2026-11-30

- Local facts are answered from this computer. `local_fact_request` in `pcs_agent/tools.py`
  routes `What time is it?`, `What's today's date?` and `What day is it?` to the new `local_time`
  and `local_date` tools, which read the system clock and name the zone and UTC offset:
  `It is 23:49 on Monday, 30 November 2026 (UTC+00:00), from this computer's clock.`
- Plain arithmetic goes to `calculate`. `arithmetic_request` normalises `plus`, `minus`, `times`,
  `multiplied by`, `divided by`, `x`, `^`, `squared`/`cubed` and `15% of 80`; `evaluate_expression`
  parses the result with `ast` and accepts only numbers, parentheses, unary signs and
  `+ - * / // % **`, refusing names, calls, attributes, powers above 64, division by zero and
  results above 1e15.
- Unit conversion goes to `convert_units` for length, mass, volume, time and temperature, so
  `Convert 10 km to miles`, `How many miles is 10 km?` and `100 c in f` are answered locally. Units
  must be of the same kind, an unknown unit is refused, and a temperature below absolute zero is
  refused.
- These four read-only tools are offered to the model as an alternative to guessing, and the direct
  route answers with no model call and no web request. A question that names another place, such as
  `What time is it in Tokyo?`, is not answered from the local clock and keeps its model route.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.21.

## [3.3.20] - 2026-11-30

- `Apply-Strident-Update.cmd` no longer runs the full suite and the model diagnostic after
  copying. `apply_update.verify` installs the pinned dependencies, runs
  `guard_strident.py --integrity`, an import smoke test of `main` and the agent modules, and one
  headless direct command (`System health`) against temporary data with
  `QT_QPA_PLATFORM=offscreen`. The full suite (`verify_app.py`) stays in the installer and in CI,
  and `Check-Strident.cmd` still reports the model on the machine that has it.
- The updater offers to close a running Strident instead of only refusing. `check_not_running`
  lists the app and diagnostic processes opened from the folder with their PIDs, warns that
  unsaved work is lost, and asks `Close it and continue the update? [y/N]`; on yes it terminates
  them, kills survivors after a ten-second wait, re-checks, then backs up and copies. The prompt
  appears only where a console can answer it, so CI and a redirected stdin stop with the PIDs
  instead. The launch guard's child process now counts as the running app, because
  `Launch-Strident.cmd` starts the window through `guard_strident.py --child` rather than
  `main.py`.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.20.

## [3.3.19] - 2026-11-30

- A weather question now goes to a weather endpoint that geocodes the place, not to a search
  engine. `weather_place` in `pcs_agent/tools.py` recognises an explicit weather ask and takes the
  place after the last `in`/`for`/`at`/`near` (or a `<place> weather` phrase), dropping time words
  such as `today` or `this week`; `live_data_request` returns the new `weather` tool, which reads
  `wttr.in`'s JSON report and names the place the service resolved. `What is the weather today in
  Columbia, Missouri?` is sent as `place="Columbia, Missouri"` and answers `Weather for Columbia,
  Missouri, United States of America: Cloudy, 8°C (46°F).` with today's high and low, instead of
  returning another city's search result. A request with no place is resolved from the connection
  and says which place it used; a resolution that is not the name given is reported rather than
  presented as that place, and a place the service cannot resolve is refused with a plain message.
- Writing and conversation keep the model: `Write a weather report for my product`, `Explain how
  temperature affects glue`, `Describe the weather in a caption` and `What does the weather mean
  for my sales` are unchanged, `open weather` still launches an app of that name, and a stated page
  (`What is the weather on https://wttr.in/Columbia,MO?`) is still read directly.
- A search that returns nothing usable says so and stops. `ToolRunner.search_web` drops items with
  no URL and returns `ok: False` with "No usable web results were returned for '<query>'. Nothing
  was written from the search. Try different words, or name the page to read." instead of a generic
  endpoint error, and the model loop ends the task with that sentence rather than giving the model
  another turn to answer from memory.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.19.

## [3.3.18] - 2026-11-30

- `verify_manifest.py` now works in an installed copy. Without a git checkout it reads the shipped
  `SHA256SUMS.txt` and compares the folder with it in both directions — every listed file must be
  present and unchanged, and every shipped file present must be listed — so an altered, deleted or
  added source file is named. `Verify-Manifest.cmd` needed no change, and a customer install no
  longer has to fall back to `guard_strident.py --integrity`.
- Git mode is unchanged and still checks the manifest against the tracked file list; it remains the
  only mode that inspects `git ls-files` or regenerates the manifest. `--write` now explains that it
  needs the checkout instead of failing generically, and `--installed` forces the folder check
  inside a checkout.
- Both modes print the mode used, name every difference, and check `SHA256SUMS.sig` against
  `release_key.json`.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.18.

## [3.3.17] - 2026-11-30

- The console now has one rule for repeating tool output. `runtime.execute` marks a result whose
  reply was assembled from its evidence (`reply == evidence_reply(evidence)`) with
  `reply_from_evidence`, `coding_task.finish` marks its detail reply the same way, and
  `pcs_agent/ui.py` prints a reply only when that mark is absent and nothing was streamed. The two
  string comparisons added in 3.3.15 (`reply` against `summary`, `reply` against a printed tool
  body) and the `shown_tool_replies` list are removed.
- Fixes a case the comparisons missed: a multi-step direct command such as `open notepad and open
  calculator` printed both tool lines and then the whole joined reply again. It now prints the two
  tool lines and the final status only.
- Evidence is unchanged; the task pane still shows the reply and the tool evidence.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.17.

## [3.3.16] - 2026-11-30

- A successful coding run no longer repeats its detail in the console. The console now prints one
  line per coding tool (`sandbox_status: Available`, `coding_write: Saved complete revision with
  2 files.`, `sandbox_tests: Tests passed`) and then `COMPLETE: Tests passed`; the saved path and
  the test output appear once, in the task pane's reply and `TOOL EVIDENCE` section. `pcs_agent/ui.py`
  skips the extra formatted body for `CODING_TOOLS` and does not print a reply for a task that
  reported a coding tool, while `coding_task.finish` still returns that detail as the reply.
- Evidence is unchanged: `result['evidence']` keeps the same `sandbox_status`, `coding_write` and
  `sandbox_tests` entries with their `ok`, `summary`, `path` and `output` fields.
- Search and read results still print their titles, snippets, URLs and page text in the console; the
  change applies only to the coding tools that the evidence pane already lists.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.16.

## [3.3.15] - 2026-11-30

- A routed failure in the Task Console now prints once as a log line and once as the final status.
  `coding_task` in `pcs_agent/coding.py` no longer repeats its summary inside the reply (the reply
  now carries only evidence detail such as a saved path or test output), and the console skips a
  tool body or reply that is the same sentence it just printed as the `name: summary` line or the
  `NEEDS ATTENTION:`/`COMPLETE:` line. `sandbox status` on a PC whose Docker engine is not Linux
  now reads `[id] coding_error: The default Docker engine must be running Linux containers...`
  followed by `[id] NEEDS ATTENTION: ...` instead of the same sentence three times.
- The evidence entry is unchanged: `result['evidence']` still holds the `coding_error` result with
  its `ok` flag and summary, and the task pane still shows it.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.15.

## [3.3.14] - 2026-11-30

- A question that needs current facts now searches the web instead of asking the local model.
  `live_data_request` (`pcs_agent/tools.py`) recognizes weather, forecast, temperature, news,
  prices and scores in a question and runs `search_web` directly, so "What is the weather today in
  Columbia, Missouri?", "What's the price of the new iPhone?", "Who won the Chiefs game last
  night?" and "Any news?" return the retrieved titles, snippets and URLs instead of a guess or a
  240-second timeout. The route is the same direct plan `Search the web for <topic>` already used,
  so the log says `Route: direct. Ollama will not be called.`
- A question that names a page ("What is the weather on https://wttr.in/Columbia,MO?") reads that
  page with `read_web` instead of searching.
- Writing, teaching, opinion and conversation requests keep the text-only route: "Write a weather
  report for my product", "Draft a news release for my store", "Explain how temperature affects
  glue", "Describe the weather in a caption", "What does the weather mean for my sales" and
  "How are you?" are unchanged, and "open weather" still launches that name as an app.
- The evidence is the search provider's own ranking, not a verified forecast: a live search from
  here for "weather today in Columbia, Missouri" returned the searcher's location instead, while
  "weather Columbia, Missouri" returned the named city. A question naming a page is the
  deterministic option, since `read_web` fetches exactly that URL.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.14.

## [3.3.13] - 2026-11-30

- The Website assistant, Write and debug Python projects and Agent teams pages now scroll. Those
  pages were added to the page stack directly, so a page taller than the window was cut off at the
  bottom with no way to reach the rest: at 1000×680 the Agent teams page needs 781 px of height in
  a 283 px page area, and its lower buttons (`Add bot`, `Move up`, `Update selected bot`) sat below
  the window. Each page keeps its own minimum size (254, 488 and 405 px wide) inside a
  `QScrollArea`, so a short window gains a vertical scrollbar (401 px of content on Agent teams at
  1440×880, 616 px at 1000×680) and no page shows a horizontal scrollbar at either size.
- Store and Memory use the same `scrollable()` helper in `pcs_agent/ui.py` instead of repeating the
  scroll-area setup.
- `tests/test_ui.py` checks at 1000×680 that each of those three pages is a scroll area and keeps
  at least its own minimum size, so a page added to the stack directly fails the suite.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.13.

## [3.3.12] - 2026-11-29

- `Audit product <id>` now fetches the product's checkout link once, bounded to eight seconds, and
  records its HTTP status, final URL and content type in the audit. A link that cannot be reached,
  times out or answers HTTP 400 or above is an issue: the local check fails and `Export listing`
  refuses, so a dead or mistyped link stops looking like a healthy listing.
- The audit and `store_audit` description keep the distinction: an answer proves the page responds,
  not that a purchase, its download or the current price are correct. A host's browser cookie
  challenge is recorded as unread rather than passed.
- Redirects are followed only to public addresses, using the same target validation as the website
  tools, so a checkout link cannot be used to reach a private network address.
- The build constant, this changelog, the README, START-HERE and the integrity manifest report
  3.3.12.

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
- Instagram drafts now take their card art from the local image service (`images.request`,
  AUTOMATIC1111-compatible, bounded to 120 s): one 640×800 image per product, prompted with the
  product title and description and a negative prompt against text, with nothing drawn onto the
  image. The gradient card is kept when the service is unavailable, not configured or returns an
  unusable answer, and the reason is reported with the draft.
- Generated Instagram posts are checked against Instagram's published feed limits before handover:
  aspect ratio inside 4:5 to 1.91:1, JPEG or PNG up to 8 MB, 1-20 images, carousel items sharing the
  first image's ratio, a caption of at most 2,200 characters, 30 hashtags and 20 @mentions. `Prepare
  next Instagram post` refuses a post that would fail and lists every problem; drafting reports the same
  checks per post. The caption templates now cap hashtags at the five the help centre describes, and a
  PNG is noted as app-only because the publishing API takes JPEG. Limits come from Meta's IG User Media
  reference, read 2026-11-29; they are published limits, not proof that Instagram accepts an upload.
- The store audit now reports a checkout link it cannot even attempt — a malformed link, refused DNS
  or a blocked address — as a normal issue with the reason, instead of letting the probe abort the
  whole task. The internal test-only `_skip_checkout_check` switch is gone; the spawned-worker tests
  run the real probe and assert the audit evidence and flow, not a particular host's answer.
- `Release instagram hold <post-id>` (also `Clear instagram hold <id>`, the `instagram_release` tool and
  a `Release hold` button on the Store page) writes `released_at` and an optional `release_note` into the
  content state the queue reads, so a held post is READY again and `Prepare next Instagram post` can pick
  it up. Other posts' records are preserved; an unknown post, a post that is not on hold, and a post
  already recorded as published are refused without a write.
- The Store page now has buttons for `Generate Instagram drafts`, `Rewrite with my model`, `YouTube pack`,
  `Prepare next post` and `Record published post`. Each submits the same reviewed command the console uses
  (a selected product narrows the draft to that product), and the record button asks for the post ID and
  URL, refusing a blank ID or a non-public link before anything is submitted.
- `Record instagram post <post-id> <url>` (also `Mark instagram post <id> published at <url>` and the
  `instagram_record` tool) writes `published_url` and `recorded_utc` into the content folder's
  `state.json`, the file the queue already reads. A recorded post reports as `recorded_published` and
  `Prepare next Instagram post` moves on, so the queue can finally drain. Other post records are
  preserved, a replacement URL reports the one it replaced, and an unknown post ID or a non-public
  URL is refused with no write.
- Generated content now tags the checkout link per channel: Instagram captions and YouTube
  descriptions carry `utm_source=instagram|youtube&utm_medium=social`, and the exported listing page
  carries `utm_source=website&utm_medium=listing`, each with `utm_campaign=<product-id>`. The product
  record keeps its plain link, an existing UTM on that link is replaced instead of duplicated, a
  model rewrite that repeats the plain link has it upgraded in place, and the export folder gains
  `links.json` with the plain and tagged versions so the attribution can be checked.
- A deterministic claim guard now checks model rewrites: every number, price, percentage and page
  count (including counts written in words, and `2,200` versus `2200`) must already appear in the
  product record or the draft template. A rewrite that states one that does not is sent back once
  with the offending numbers named; if the second answer still invents one, the template is used and
  the reason is reported. No model is asked to judge this, so the rule cannot drift.
- An existing `card.png` you supplied is never replaced; only the app's own deterministic
  placeholder is upgraded when the image service answers on a later run.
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
