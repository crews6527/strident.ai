# Desktop update (3.3.44)

See [Windows and Mac launch instructions and live acceptance checks](docs/desktop-recovery.md). Every launcher `.cmd` says to extract the whole package when its companion file is missing, which covers both the ZIP preview and a file copied out on its own, described under [3.3.42 changes](#3342-changes). The manifest check now names a tracked file it does not cover, described under [3.3.39 changes](#3339-changes). Releases are signed from this build on, described under [3.3.38 changes](#3338-changes). `Tag-Strident-Release.ps1` searches fetched refs when it resolves a release commit, described under [3.3.37 changes](#3337-changes). `Apply-Strident-Update` also checks that the desktop shortcut starts the folder it just updated and offers to retarget it, described under [3.3.36 changes](#3336-changes); the 3.3.35 compliance change is under [3.3.35 changes](#3335-changes), and the 3.3.34 shortcut-alias fix is under [3.3.34 changes](#3334-changes). A request to speed up this computer is answered from measured resources without the model, described under [3.3.44 changes](#3344-changes). `pypdf` is pinned to 6.21.4, clearing the ten open high-severity PDF-parser advisories, described under [3.3.43 changes](#3343-changes). Real model generation on your computer still requires live verification.

## Build version

The build identifies itself with `pcs_agent.__version__`. The console title, the task log, `apply_update.py` and Check-Strident (`diagnose_install.py`) read that constant rather than this page. [CHANGELOG.md](CHANGELOG.md) records every release, the current release is tagged `v3.3.44` in Git, and Check-Strident fails when the installed constant and the newest changelog entry disagree.

## Tag a release

`Tag-Strident-Release.ps1` performs the release-tag step from the repository, so it does not have to be retyped. Run it from the repository root once the release commit is on `origin/strident.ai` and you can push to the repository:

```powershell
.\Tag-Strident-Release.ps1 -DryRun
.\Tag-Strident-Release.ps1
```

Run `-DryRun` first: it resolves the same commit and reports it without creating or pushing a tag, and the Windows CI job runs that same check on every push.

It also checks the release signature first: a commit that carries `release_key.json` must carry a matching `SHA256SUMS.sig`, and the tag message records which key verified it, or that the commit is unsigned. Pass `-VerifySignature` to run only that check and exit 0 or 1 without creating or pushing anything; `tests\tag_signature_smoke.ps1` walks a scratch repository through unsigned, missing, stale and matching signatures so the refusal can be seen.

No argument is needed, even when the branch tip is a later documentation commit: it reads the version from `pcs_agent/__init__.py`, then tags the commit that already carries tag `v<version>` or, when the tag is missing here, the newest commit that reports `__version__ = "<version>"` and carries a matching `SHA256SUMS.sig`. Before the first release key ships there is nothing to verify, so it falls back to the commit that set the version.
It refuses to tag a commit whose build version differs, stops once the checkout ships `release_key.json` and no commit for the version has a valid signature (naming the commit it found and why), creates the annotated tag only when it is missing, pushes just `refs/tags/v<version>`, and confirms with `git ls-remote` that the remote reports the tag on that commit. Re-running it is safe: an existing tag is accepted only when it points at that commit, and a tag already published there is not pushed again. Pass `-Commit <sha>` (and `-Version` if the build file does not carry it yet) to tag a specific commit instead. It creates no GitHub release page and moves no branch.

## 3.3.44 changes

`help optimize this device so you are able to function better`, `optimize my PC`, `make this computer faster`, `help this device run better` and `Make Strident run faster` take a direct route that reads this computer instead of asking the model. `device_advice` reports the operating system, physical and logical cores with peak MHz, total and available memory, free disk in the settings folder, the selected model and the settings that govern a run. It then names only the settings that do not fit those measurements: inference threads below the logical core count, a keep-alive of `0` or `30s`, a context below 2,048 tokens, more than 512 output tokens on four or fewer logical cores, a task ceiling not longer than the first-response wait, and under 4 GB of available memory. The command reads no network, changes nothing and calls no model, so the answer arrives in under a second even when the selected model would take minutes or time out. A request that merely mentions a device keeps its writing route, so `optimize my website copy` still goes to the model. Measured on this computer with the model client patched to raise: route `direct`, tool `device_advice`, status `complete`. The reply states what it did not measure — tokens per second and first-token time, which `Test-Ollama.cmd` reports — rather than guessing them.

## 3.3.43 changes

`pypdf` moves from 6.21.1 to 6.21.4, clearing all ten open high-severity advisories for malformed
PDFs in the Store page's page-count audit. The third-party notices, the bundled license text and
`docs/dependency-audit.json` record the new pin. See [docs/verification.md](docs/verification.md).

## 3.3.42 changes

The ZIP-preview guard now says the folder is not a complete Strident folder and names the missing
file, which is accurate whether the command came from the ZIP preview or was copied out on its own.
See [docs/verification.md](docs/verification.md).

## 3.3.41 changes

`Launch-Strident.cmd` and `Apply-Strident-Update.cmd` now use the same ZIP-preview guard as the
installer and shortcut commands: started from inside the downloaded ZIP, they say to extract the
whole package instead of reporting a missing environment or a Python error. A real installation
whose `.venv` is missing still gets the `Recover-Strident.cmd` message. See
[docs/verification.md](docs/verification.md).

## 3.3.40 changes

`Create-Desktop-Shortcut.cmd`, `Install-Strident.cmd` and `Recover-Strident.cmd` now check for their
`.ps1` beside them before starting PowerShell. Windows extracts only the one `.cmd` you double-click
from inside the downloaded ZIP, so the command used to stop with a raw `-File ... does not exist`
error; it now says to extract the whole ZIP first and waits for Return. See
[docs/verification.md](docs/verification.md).

## 3.3.39 changes

`Verify-Manifest.cmd` and the `manifest` CI job now name any tracked file that `SHA256SUMS.txt`
does not list, instead of skipping files the package does not ship. The three committed `.cpgz`
launcher archives that check used to miss are removed. See
[docs/verification.md](docs/verification.md).

## 3.3.38 changes

Releases are signed from this build on. `Sign-Release.ps1 -CreateKey` created the release key on this
computer and wrote the public half to `release_key.json`; `Verify-Manifest.cmd --write` rebuilt
`SHA256SUMS.txt` with that key listed, and `Sign-Release.ps1` signed the rebuilt manifest into
`SHA256SUMS.sig`. `Verify-Manifest.cmd` and the `manifest` CI job refuse a tree whose manifest changed
after signing, and a tree that ships the key without a signature, naming it as a signature problem
instead of a stale manifest; `Apply-Strident-Update` refuses such a package before copying any file.
Every earlier release was accepted unsigned because no key existed. See
[docs/verification.md](docs/verification.md).

## 3.3.37 changes

`Tag-Strident-Release.ps1` now searches fetched refs (`git log --all HEAD`) when it resolves a
release commit with no `-Commit`, so the `fetching origin...` retry in an installed copy can find
the release commit it just fetched. See [docs/verification.md](docs/verification.md).

## 3.3.36 changes

`Apply-Strident-Update` checks that the desktop shortcut starts the folder it just updated, and
offers to retarget it (or create one) when the shortcut still names an older copy. A scripted
update prints the `Create-Desktop-Shortcut.cmd` command instead of prompting. See
[docs/verification.md](docs/verification.md).

## 3.3.35 changes

A compliance check reports a host's browser cookie challenge as a blocker instead of solving it, so
the evidence route no longer replays a host's JavaScript challenge. `same_origin` stays in the
direct website tools: `Check my website`, `Check my website for broken links` and `read <url>`
still read the website in Settings through its challenge. The blocker now says `Use Check my
website for the site in Settings or read <url> to read it directly; the compliance check does not
use browser cookies.` See [docs/compliance-checks.md](docs/compliance-checks.md) and
[docs/verification.md](docs/verification.md).

## 3.3.34 changes

The build notice resolves both folders before comparing them, so a Windows shortcut written with
an 8.3 short name (`RUNNER~1`) and the macOS `/var` → `/private/var` alias no longer make the
shortcut's own folder look like a different copy. CI runs the full unit suite on `windows-latest`
with the native Qt entrypoint test, and `Tag-Strident-Release.ps1 -DryRun` works again under Windows
PowerShell 5.1. See [docs/verification.md](docs/verification.md).

## 3.3.33 changes

Starting Strident from a folder other than the desktop shortcut's target now prints a `BUILD NOTICE`
before the app opens: the running build and folder, the installed build, folder and shortcut, and
whether this copy is older, newer or the same build. The notice is written to the startup log as
well, a copy with a stale manifest still reports itself, and starting the shortcut's own folder
prints nothing. See [docs/verification.md](docs/verification.md).

## 3.3.32 changes

`system_health` typed as a command now runs the CPU and memory check directly; before, it matched
no direct command, was classified as writing, and was offered no tools, so it could only end in an
Ollama timeout for work that needs no model. `open notepad strident` now launches Notepad: a
trailing wake word is not part of the app name, the same rule a weather place already used. An app
actually named `Strident` is still looked up by that name. See [docs/verification.md](docs/verification.md).

## 3.3.31 changes

`Install-Strident.ps1` verifies the install by running the whole suite. Five tests depended on the
platform rather than the app and failed on Windows, so a good build ended with
`Verification failed. Do not replace the existing installation.` The caption handoff now reads
`caption.txt` with one line ending (Windows editors save CRLF), two tests resolve the temporary root
instead of comparing the upper-case `TEMP` spelling with the app's canonical path, the launch-guard
test releases its child's working directory before the temporary folder is removed, and the
coding-cancel test waits against one 20-second deadline instead of two seconds per event. Every
assertion is unchanged; see [docs/verification.md](docs/verification.md).

## 3.3.30 changes

A grounded marketing write is answered as writing, whatever the page it quotes contains. The step that composes the marketing prompt used to be classified again from that prompt, and real page text carries verbs like `View & buy`, `Download` and `Save the draft`, so the writing step was treated as an action request: it offered tools, the model answered without calling one, and the run ended `needs attention` with `No action was performed` while the marketing text sat unused in the reply. The writing step now runs with `force_text`, so it uses the writing prompt, offers no tools, and returns the marketing content as complete. Untrusted page text can no longer select tools for that step.

## 3.3.29 changes

A command that begins with the wake word takes the direct route. `Strident open Notepad` matched no direct command, so it was sent to the selected model and waited on Ollama for a task the app answers without inference. `WAKE_PREFIX` in `pcs_agent/tools.py` removes one leading `Strident`/`Strident.AI` (optionally after `hey`, `ok` or `okay`, with any comma, colon or semicolon) before the direct-command checks. A later mention of the name is untouched, `Open Strident` still opens an app by that name, and a command with a second action still goes to the model.

## 3.3.28 changes

A compliance check reads the website in Settings even when that host gates non-browser clients. The check used to refuse a host cookie challenge unconditionally, so `check my website … for compliance` answered `This host requires a browser cookie` on a host whose page `Check my website` had just read. `same_origin` in `pcs_agent/tools.py` compares scheme, host and port, and the compliance check solves the challenge only for that configured website; any other host's challenge is still reported as a blocker. The direct website tools use the same rule, so a Settings URL with a trailing slash or a path keeps its host cookie.

## 3.3.27 changes

A marketing-content request that names your website is answered from the site and your product records. `write marketing content for my website`, `create a launch post for my site` and `write sales copy for https://…` used to be treated as writing requests and sent to the model with no site facts; a model with nothing to read called the live site inactive. `marketing_site_request` in `pcs_agent/content.py` now recognises the request and returns the site it names — an explicit URL, a bare domain, or the Website URL in Settings — and `runtime.execute` runs `website_audit` on that page and `store_products` for your saved records first. The writing prompt gets the page title, description, source findings and text, plus each product's title, description and checkout link, and is told the page answered, not to call the site inactive or empty, and not to invent products, prices, benefits or links. A page that cannot be read stops the task with the check's own message instead of writing from memory. `write website copy for the homepage` names no site and keeps its text-only route.

## 3.3.26 changes

A weather question no longer keeps a trailing wake word in the place. `clean_place` in `pcs_agent/tools.py` dropped a leading `Strident`/`Strident.AI` but nothing at the end, so `what is the current temp in columbia, missouri strident?` asked `wttr.in` for `columbia, missouri strident`, which that endpoint refuses as an unresolvable place. It now removes a trailing exact `Strident` or `Strident.AI` (with the separator before it and an optional closing period), so the question asks for `columbia, missouri` and answers for Columbia, Missouri; a place that is only `Strident` becomes no place, and the endpoint resolves the location from your connection and says which place it used.

## 3.3.25 changes

A weather question that names a place the endpoint cannot resolve now says so. `wttr.in` answers HTTP 500 with `location not found` for a name it cannot resolve, so `what is the current temp in columbia, missouri stirdent?` ended as `weather: HTTP Error 500: Internal Server Error` and `NEEDS ATTENTION`, naming neither the place nor a fix. `ToolRunner.weather` catches that error, reads the endpoint's short body and reports `The weather endpoint does not recognise '<place>'. Type a city and region, for example Weather in Columbia, Missouri.`; another status is reported with its number, a connection failure says the request did not complete, and neither case invents weather.

## 3.3.24 changes

The first CI manifest step (`Check the committed manifest`) names a release-signature problem as one. `apply_update.manifest_files` verifies `SHA256SUMS.sig` together with the checksums, so a missing, stale or unusable signature failed that step as `SHA256SUMS.txt is out of date:` — a fix that rewrites a manifest already matching the tree. It now prints `This commit ships release_key.json, so SHA256SUMS.txt must carry a matching SHA256SUMS.sig:` with the reason `verify_manifest.signature_problems` reports, exactly as the dedicated signature step does, and says `SHA256SUMS.txt is out of date:` only when the manifest really drifts from the tracked tree. Both steps print through the new `verify_manifest.report_signature_problems`, so their wording cannot drift apart again.

## 3.3.23 changes

`Tag-Strident-Release.ps1` resolves a signed release commit. The no-argument run used to choose the commit that set `__version__`, so once `release_key.json` shipped it would tag that earlier, unsigned commit while a later commit for the same version carried the key and a matching `SHA256SUMS.sig`. It now takes the newest commit that reports the version and verifies, keeps an existing `vX.Y.Z` tag as the release commit, and falls back to the commit that set the version only while no release key ships. If the checkout ships `release_key.json` and no commit for that version has a valid signature, it stops with `No commit reports version X with a matching SHA256SUMS.sig`, names the commit it found and why its signature failed, and tags nothing. `-Commit <sha>` still tags the commit you name, and the tag message records that commit's signature result.

## 3.3.22 changes

`Sign-Release.ps1 -CreateKey` creates the key and writes `release_key.json`; it no longer signs the manifest. The old run signed `SHA256SUMS.txt` before `release_key.json` was part of the tree, so the signature it reported could never survive the required `Verify-Manifest.cmd --write`. The script now says `Nothing has been signed.` and prints the four commands that finish the first signed release: `git add release_key.json`, `Verify-Manifest.cmd --write`, `Sign-Release.ps1`, `Sign-Release.ps1 -Verify`. Signing and `-Verify` behave as before, and the run still refuses to overwrite an existing private key or to use fewer than 2048 bits.

## 3.3.21 changes

Local facts are answered here instead of by the model or a search. `local_fact_request` sends `What time is it?` and `What's today's date?` to `local_time` and `local_date`, which read the system clock and name the zone and UTC offset; plain arithmetic (`What is 2+2?`, `Calculate 17 times 23`, `What is 15% of 80?`) goes to `calculate`, which parses the expression with Python's `ast` and accepts only numbers, parentheses, unary signs and `+ - * / // % **`, refusing names, calls, powers above 64, division by zero and results above 1e15; and `Convert 10 km to miles`, `How many miles is 10 km?` or `100 c in f` go to `convert_units` for length, mass, volume, time and temperature, refusing units of different kinds and temperatures below absolute zero. A question that names another place, such as `What time is it in Tokyo?`, is not answered from the local clock and keeps its model route.

## 3.3.20 changes

An update is quicker and does not run your machine's model. `apply_update.verify` now installs the pinned dependencies, runs `guard_strident.py --integrity`, imports `main` and the agent modules headlessly, and runs one direct command (`System health`) against temporary data with `QT_QPA_PLATFORM=offscreen`. The full suite (`verify_app.py`) stays with `Install-Strident.cmd` and in CI, and `Check-Strident.cmd` still reports the model on the computer that has it. If Strident is open from the folder being updated, the updater lists the processes and their PIDs, warns that unsaved work is lost, and asks `Close it and continue the update? [y/N]`; on `y` it closes them and continues. The prompt appears only where a console can answer it, so a scripted run stops with the PIDs instead. A window started by `Launch-Strident.cmd` is now recognised, because it runs through `guard_strident.py --child` rather than `main.py`.

## 3.3.19 changes

Weather questions no longer go to a search engine. `weather_place` in `pcs_agent/tools.py` recognises an explicit weather ask and takes the place after the last `in`/`for`/`at`/`near` (or from a `<place> weather` phrase), dropping time words such as `today` or `this week`; `live_data_request` returns the new `weather` tool, which reads `wttr.in`'s JSON report, prints the place the service resolved, the current conditions and today's high and low, and refuses a place it cannot resolve. `What is the weather today in Columbia, Missouri?` is sent as `place="Columbia, Missouri"` and answers `Weather for Columbia, Missouri, United States of America: Cloudy, 8°C (46°F).` A request naming no place uses the location resolved from your connection and says so; when the service answers for a different place than the one named, that is stated instead of being presented as the named place. Writing requests such as `Explain how temperature affects glue`, `open weather` and a stated page such as `What is the weather on https://wttr.in/Columbia,MO?` keep their previous routes.

A search with nothing usable now says so and stops. `ToolRunner.search_web` drops results with no address and returns "No usable web results were returned for '<query>'. Nothing was written from the search.", and the model loop ends the task with that sentence instead of giving the model another turn to answer from memory.

## 3.3.18 changes

`Verify-Manifest.cmd` now works where the package is installed. `verify_manifest.py` required a git checkout, so in a customer copy it stopped with "this command needs a git checkout", and the only way to check the file layout was `guard_strident.py --integrity`. With no checkout it now reads the shipped `SHA256SUMS.txt` and compares the folder with it in both directions: every listed file must be present and unchanged, and every shipped file present must be listed, so an altered, deleted or added source file is named. `--write` still needs the tracked list and now says so instead of failing generically; `--installed` forces the folder check inside a checkout. Git mode is unchanged and remains the only mode that inspects the tracked tree or regenerates the manifest. Both modes print the mode they used, name every difference, and verify `SHA256SUMS.sig` against `release_key.json`.

## 3.3.17 changes

One mark replaces two string comparisons. `runtime.execute` sets `reply_from_evidence` when a result's reply equals `evidence_reply(evidence)`, `coding_task.finish` sets it on its detail reply, and the console prints a reply only when that mark is absent and no text was streamed, so the tool lines and the final status are the whole console. The 3.3.15 checks against `summary` and against previously printed tool bodies, plus the `shown_tool_replies` list, are gone. A multi-step direct command such as `open notepad and open calculator` no longer repeats both tool lines in its reply; the task pane still shows the reply and `TOOL EVIDENCE`, and the evidence entries are unchanged.

## 3.3.16 changes

A successful `/code` or `/testcode` run keeps its detail in one place. `pcs_agent/ui.py` no longer prints the extra formatted body for the coding tools (`sandbox_status`, `coding_write`, `coding_validation`, `sandbox_tests`, `coding_error`), and it does not print a coding run's detail reply (that reply is marked `reply_from_evidence`), so the console shows `sandbox_status: Available`, `coding_write: Saved complete revision with 2 files.`, `sandbox_tests: Tests passed` and then `COMPLETE: Tests passed`. The saved path and the test output remain in the task pane's reply and `TOOL EVIDENCE` section, and `result['evidence']` still holds the same entries. Search and read results still print their titles, snippets, URLs and page text in the console.

## 3.3.15 changes

A routed failure is printed once. `coding_task` in `pcs_agent/coding.py` no longer repeats its summary inside the reply — the reply now carries only evidence detail such as a saved path or test output — and the console skips a tool body or reply that is the same sentence it just printed as the `name: summary` line or the final status line. On a PC whose Docker engine is not running Linux containers, `sandbox status` now reads `[id] coding_error: The default Docker engine must be running Linux containers...` and then `[id] NEEDS ATTENTION: ...`, instead of the same sentence appearing three times. The evidence entry is unchanged: the task still records the `coding_error` result with its `ok` flag and summary, and the task pane still shows the tool evidence.

## 3.3.14 changes

A question that needs live facts now leaves the model out of the loop. `live_data_request` in `pcs_agent/tools.py` recognises weather, forecast, temperature, news, prices and scores in a question and runs `search_web` directly — the task log says `Route: direct. Ollama will not be called.` — so `What is the weather today in Columbia, Missouri?` returns the retrieved titles, snippets and URLs rather than a guess or a timeout. A question that names a page, such as `What is the weather on https://wttr.in/Columbia,MO?`, reads that page with `read_web` instead. Only questions about those subjects take this path: `Write a weather report for my product`, `Draft a news release`, `Explain how temperature affects glue`, `Describe the weather in a caption` and `What does the weather mean for my sales` are still answered as text by the selected model, ordinary conversation is unchanged, and `open weather` still launches an app of that name. The results are the web search's own ranking, not a verified forecast: in testing, a weather query could return the searcher's own city rather than the named one. For a specific place, `read https://wttr.in/Columbia,MO` fetches that page directly.

## 3.3.13 changes

The Task Console's Website, Coding and Agent teams pages now scroll. Added directly to the page stack, each was cut off at the bottom of the window: at 1000×680 the Agent teams page needs 781 px of height where the window leaves 283 px, so its lower buttons — `Add bot`, `Move up`, `Update selected bot` — could not be reached. Each page now keeps its own minimum size (254, 488 and 405 px wide) inside a scroll area, so a short window gains a vertical scrollbar (401 px of content on Agent teams at 1440×880, 616 px at 1000×680) and no page needs sideways scrolling at either size. Store and Memory use the same helper.

## 3.3.12 changes

A product audit now fetches the checkout link once, bounded to eight seconds, and records `status`, `final_url`, `content_type` and whether the host returned a browser cookie challenge. A link that cannot be reached or answers HTTP 400 or above is an issue: the audit fails and `Export listing` refuses, so a dead or mistyped link no longer looks like a healthy listing. A page that answers is reported as exactly that — the audit still says a purchase, its download and the price are unverified — and a challenge is reported as unread, not passed. Before a post is handed over, `Prepare next Instagram post` checks it against Instagram's published feed limits — aspect ratio inside 4:5 to 1.91:1, JPEG or PNG up to 8 MB, 1–20 images, carousel items sharing the first image's ratio, a caption of at most 2,200 characters, no more than 30 hashtags and 20 @mentions — and refuses a post that would fail, naming each problem. The numbers come from Meta's IG User Media reference (read 2026-11-29); Instagram's help centre now also says up to 5 tags per post, so the templates cap at five and more than five is reported as a note rather than a blocker. These are the published limits, not a guarantee that Instagram accepts the upload. The Store page carries the same actions as buttons — `Generate Instagram drafts`, `Rewrite with my model`, `YouTube pack`, `Prepare next post` and `Record published post` (which asks for the post ID and URL, prefilled from the selected product, and validates the link before submitting). `Record instagram post <post-id> <url>` (or `Mark instagram post <id> published at <url>`) writes the published URL into the content folder's `state.json`, exactly where the queue already looks, so `Prepare next Instagram post` moves on to the next READY post instead of returning the same one forever. A recorded post shows as `recorded_published` in `Show my instagram queue`; the URL is your own report and the app does not check the post exists. Every generated link is tagged so the channels can be told apart in analytics: captions carry `utm_source=instagram&utm_medium=social`, YouTube descriptions `utm_source=youtube&utm_medium=social`, and the exported listing page `utm_source=website&utm_medium=listing`, each with `utm_campaign=<product-id>`. The product record keeps its plain checkout link, an existing UTM on that link is replaced rather than duplicated, and the exported folder writes `links.json` with both versions. Model rewrites are also checked for invented facts: any number, price or page count in a rewritten caption or description that appears in neither the product record nor the draft is sent back once with the offending numbers named, and a second answer that still invents one is dropped in favour of the template, with the reason reported. Instagram drafts now get their card art from the local image service (AUTOMATIC1111-compatible, `image_url` in Settings): one 640×800 image per product, no text drawn on it, with the gradient card kept whenever the service is not running. An existing card you supplied is never replaced, and only the app's own placeholder is upgraded on a later run. Redirects are followed only to other public addresses. On a host that answers every path with a challenge (as promptcopystudio.42web.io does), the audit can confirm the host responded but cannot tell a real product page from a wrong slug; a host that serves normal pages gives a usable status per link.

## 3.3.11 changes

`Generate Instagram posts` writes a caption and a branded card for every saved product into the
Instagram content folder from Settings and adds a READY entry to `manifest.json`, so
`Prepare next Instagram post` returns real files to upload; `Create Instagram posts for
<product-id>` does one product. An existing caption, card or hold is kept. `Create YouTube pack
<product-id>` writes three title options, a description, tags, thumbnail text and script beats to
`workspace/youtube_packs/<id>-<hex>/`, inside YouTube's field limits. Both use only the saved
product record, invent no benefits, need no account and upload nothing.

`Rewrite Instagram posts` (or `Rewrite Instagram posts for <product-id>`) and
`Rewrite YouTube pack <id>` add the optional model pass: the draft goes to the model selected
in Settings with the permanent policy and an instruction to keep every stated fact and the
checkout link, and the result is fitted to the 2,200-character caption or 5,000-character
description limit. With no model selected, Ollama closed, a timeout or a truncated answer, the
template is written instead, the result names the fallback and the reason, and the draft is
still queued. A rewritten caption keeps the previous text as `caption.previous.txt`.

## 3.3.10 changes

`open netflix`, `open youtube`, `open gmail` and the other named sites in `SITE_ALIASES`
now hand their real URL to the default browser instead of stopping with "not registered".
Only an exact name in that table is treated as a site, so an ordinary word still routes to
desktop-app registration, a custom app registered under the same name still launches its
executable, and a model-issued `open_app` call for a named site falls back to the browser.
The build constant, this page, START-HERE and the manifest report 3.3.10.

## 3.3.9 changes

Apply-Strident-Update accepts the packaged Mac launchers and `diagnostics/` files again, so an existing installation can be updated instead of the package being rejected. CI also rejects a release whose committed `SHA256SUMS.txt` no longer matches the tracked source tree, so the integrity manifest cannot go stale unnoticed. The build, this page, START-HERE and the manifest now all report 3.3.9.

## 3.3.8 fixes

Configurations used by 3.3.4 installations migrate their shipped 120-second first response wait to 240 seconds and their 180-second worker inactivity wait to 300 seconds once, so an upgrade no longer keeps timing out before the model can answer. The first-response timeout message now names the setting that controls it and says that the wait includes loading the model, and the phone settings page allows the same 2-600 second waits as the desktop app instead of capping the wait at 120 seconds.

## 3.3.7 fixes

A writing request that adds an explicit action clause now keeps the matching tool: `Review my product listing and save the draft` offers `store_save_draft` instead of ending as text with nothing saved, while `Write website copy` stays text-only. Shipped-default migration now runs once and is marked in the configuration, so a deliberately chosen 512 output tokens or 4096 context tokens is no longer raised on every launch. The Agent teams page keeps unsaved bot edits when you reorder, add or remove a bot.

## Agent teams (3.3.6)

Save up to six bots per team with their own role, optional model and instruction, then run the roster with `/bots <team-id> :: <task>`. Bots run in order as separate text-only calls with permanent policy and no tools; a failed bot preserves the previous bot's text and a truncated bot returns a partial result. Teams are stored locally and are administrator-only. See [generative capabilities](docs/generative-capabilities.md).

## Generative workflows (3.3.2)

Use `/create` for drafts, `/team` for separate planner/creator/reviewer/editor calls,
and `/capabilities` for current limits. Administrator `/image` connects to a separately
installed local image API. See [setup and verification limits](docs/generative-capabilities.md).

# October 22 repair and account update

Read docs/service-readiness.md for this release. Start the isolated environment with Live-Test.cmd after Install-Strident.cmd. Create the first administrator on the setup form. No default password is provided. Administrator-created users have isolated writing workspaces and working login/logout.

# Earlier Strident.AI 3.3.0 update

This update repairs the original desktop agent's task supervision and adds a browser console, durable task traces with explicit retry/export, and private phone access through Tailscale. Existing Store, Memory, Website, coding and CurbSentry adapter pages remain available.

Start with [START-HERE.txt](START-HERE.txt). To update an existing Windows installation, extract the package separately, close the installed app, then run `Apply-Strident-Update.cmd`. To install a new copy, run `Install-Strident.cmd`. The update backs up source and rolls source back if verification fails, reinstalling the dependency versions the installation had before the update so the old code still starts. It also removes source files the new package no longer ships, keeping a copy of them in the backup, and touches no file that neither package lists. It does not replace your personal configuration or database.

The former whole-task timeout is now a **worker inactivity deadline** (`task_timeout`, default 300 seconds). Actual model frames, tool results and worker stage transitions renew it. Parent-generated waiting notices do not. Before the first frame arrives the model is given `model_timeout` (default 240 seconds, bounded to 600) so a cold model load or a reasoning model that emits thinking first is not reported as a fault; after frames arrive, a gap longer than a quarter of that budget, capped at 90 seconds, stops the wait and reports the socket error. A separate configurable 900-second overall ceiling (`max_task_seconds`) bounds a task even while it is making progress. Existing saved values from the former shipped defaults migrate once, including the 120-second first response and 180-second worker waits 3.3.4 installations kept; other chosen values are kept. Settings labels expose these controls.

Click **Live preview / phone** for the local browser console, or use `Live-Preview.cmd` with the desktop app closed. For the phone, close Strident, run `Enable-Phone.cmd`, reopen Strident, and enable the preview. Keep the PC awake. See [phone setup and privacy](docs/live-preview.md) and the [repair report](docs/history/repair-report.md). This update does not publish the agent at `strident.ai.42web.io` and does not give ChatGPT automatic remote access to your PC.

## Existing workflows and compatibility

Strident is a Windows desktop assistant for Prompt Copy Studio. It uses Python 3.12, PyQt6 and a locally installed Ollama model. Every task logs the actual build, local source folder and selected route before it starts. Check compliance explicitly runs available website/product checks without Ollama. Startup does not automatically download or synchronize GitHub source. It retains the 3.2.1 PDF dependency patch and the Coding page. Direct website commands and polite basic commands continue to bypass model inference. Browser handoff is reported separately from verified page rendering. The cleaned source excludes old release files, duplicate uploads and bundled development environments.

## Install and launch

1. Download the release archive for the version you want from the [Releases page](https://github.com/crews6527/strident.ai/releases) and keep the `.zip`. Extract the whole archive into a folder on your Windows computer, then, after step 2 installs Python 3.12, check the file before installing: in that folder run `Verify-Release-Download.cmd "<path to the .zip>" v<version>` (Mac: `bash Verify-Release-Download.command "<path to the .zip>" v<version>`). It compares the download with the SHA-256 in that release's tag, refuses a file that does not match and names both hashes, and reports a tag that carries no hash instead of assuming the file is good. Cloning the repository also works for development. GitHub's **Source code** ZIPs are generated from the repository on demand and are not the release archive, so their hash does not match the published one.
2. Install Python 3.12, 64-bit, with the Windows `py` launcher.
3. Run `Install-Strident.cmd`. It creates `.venv`, installs the pinned dependencies, runs application checks using temporary test data and creates a desktop shortcut.
4. Open the **Strident.AI** desktop shortcut or run `Launch-Strident.cmd`.
5. In Settings, choose your workspace and an exact installed Ollama model. Use **Test writing model** to check the model before saving your choice. `Configure-Fast-Writing.cmd` can also test a small model already installed on your computer.

Python, the `.venv` the installer creates, Ollama model setup and the GPU notes are in [SETUP.md](SETUP.md). Every settings key and the local `config.json` are documented in [CONFIG.md](CONFIG.md).

Keep the project folder in place after creating the shortcut. Run `Create-Desktop-Shortcut.cmd` if you later move the project; double-click the `.cmd`, not `Create-Desktop-Shortcut.ps1`, which has no file association on this PC and does nothing when double-clicked. Dependencies need internet access during installation. Ollama and model weights are installed separately.

## Available workflows

- Ask for current facts — weather, news, prices, scores — and search the web for them without calling the model; a stated page is read directly instead.
- Read a public website, audit page metadata, check a bounded set of same-site links and save reports.
- Register local product files, check PDF page counts, check that each checkout link answers (status, final address, content type), write listing drafts and export reviewed listings. A response proves the page answers, not that a purchase completes.
- Read connected Gumroad products and review a description change before submitting it through the Store page.
- Write a caption and card per saved product into the local Instagram content queue, then prepare the next post's files for manual upload. Card art is one image from the local image service, or the gradient card when that service is unavailable; your own artwork is never overwritten. An edited caption or an existing hold is kept, a published post is recorded with `Record instagram post <id> <url>` so the queue drains, `Release instagram hold <post-id>` (also `Clear instagram hold <id>`, or the Store page's `Release hold` button) writes `released_at` into the same file so a held post becomes READY again, and an optional `Rewrite Instagram posts` pass puts the caption through the selected local model first; a rewrite may only state numbers the product record or the draft already contains. Every caption, YouTube description and exported listing carries a checkout link tagged for its channel (`utm_source`, `utm_medium`, `utm_campaign=<product-id>`) while the product record keeps the plain link.
- Write a YouTube content pack for a product: title options, description, tags, thumbnail text and script beats, ready for a recording you upload yourself.
- Save agent teams (1–6 bots with roles, optional models and instructions) on the Agent teams page and run them with `/bots <team-id> :: <task>`; bots run in order as text-only calls.
- Save confirmed memory, inspect task evidence and cancel active work.
- Open registered Windows applications and hand off URLs to your browser.
- Monitor a separately installed CurbSentry service through an optional read-only adapter.
- Write small Python projects, save each revision, run isolated tests and attempt bounded repairs from test evidence. See [Coding setup](docs/coding.md).

Try `Help`, `Open Notepad`, `Read my website`, `Check my website`, `List files`, `Show my products`, `Generate Instagram posts`, `Create YouTube pack <id>`, `System health`, `What time is it?`, `What is 15% of 80?` or `Convert 10 km to miles`. These direct commands do not need model inference. Writing and more complex requests use your selected local model.

Long requests to inspect a website for several security, privacy, SEO or compliance items now use a bounded check route with no Ollama request. The original request, public-page evidence, registered local product checks and remaining work are saved under `workspace/website_reports/compliance-*/`. A blocked website does not prevent the product checks. Up to ten local files are attempted, with 20 MB per-file and 60 MB batch limits; deferred product IDs are listed for separate checks. The task remains `needs_attention` because source implementation, hosting changes, legal review and store approval are separate work. See [compliance check scope](docs/compliance-checks.md).

Turn on **Work offline** in Settings to block web tools and show a local-only status. The browser and phone console Settings page has the same toggle and `LOCAL ONLY` status. Local tools and the local Ollama model still work, and a blocked web request returns a clear message that points to Settings.

**Start voice input** starts local microphone dictation and changes to **Stop voice input** while listening. Recognized text is added to the command field. **Speak reply** reads the latest reply aloud, and **Speech output** in Settings reads completed replies automatically. Both use the local Windows speech components (`System.Speech`). No cloud voice service is used, and no microphone is active until you press Start voice input.

The website address is configured in Settings. Page reports and listing exports are saved locally. The local authenticated preview is available on demand; its routes, inputs and session rules are documented in [API_REFERENCE.md](API_REFERENCE.md). This desktop application has no hosting, Instagram or YouTube upload adapter, no public hosted agent endpoint, no live Ring camera connection and no background microphone capture. It does not publish website changes automatically. **Keep in tray** keeps it available while Windows is running and awake.

## Personal data and backup

The release archive backs up this application version. It does not contain your personal settings, memory, products, recordings or model weights, because those were not supplied as application source.

Close Strident before copying `%LOCALAPPDATA%\PromptCopyStudioAgent` to your backup drive. That default folder contains `config.json` and `studio.sqlite3`, including saved memory, history, product records and drafts. If you changed the data directory in configuration, back up that directory instead. Also copy your configured workspace and actual product files, which remain at their selected paths.

To restore on another Windows computer, extract the release archive and run `Install-Strident.cmd`. With Strident closed, restore your personal data to its configured location, restore the workspace/product files and adjust changed paths in Settings. Install Ollama and the selected model separately. Protect backups containing personal data or account connection keys.

Do not commit configuration files, databases, account tokens, CurbSentry connection keys or customer files. A Gumroad token is held only for the current application session. CurbSentry and its recordings are separate from this repository. See [CurbSentry connection](docs/curbsentry.md).

## Checks and troubleshooting

The installer runs `verify_app.py`, which isolates the tests from your personal data. To run it again:

```powershell
.\.venv\Scripts\python.exe .\verify_app.py
```

Run `Test-Ollama.cmd` to test the configured model with a short, bounded request. An Ollama server responding to a version check does not establish that its selected model can generate a reply.

Run `Verify-Idle.cmd` for a thirty-second console CPU sample. It uses temporary app data, blocks and counts attempted Ollama requests, and reports only the console process. It does not measure microphone hardware or other processes. `inspect_directory.py` inventories this project by default and writes reports without moving or deleting inspected files.

Run `Verify-Manifest.cmd` after changing any shipped file: in a git checkout it compares `SHA256SUMS.txt` with the tracked tree and lists a file that is missing, extra, altered or still untracked, and `Verify-Manifest.cmd --write` regenerates the manifest in the committed order once the new files are added to git. In an installed copy, which has no git history, the same command compares the folder with the shipped manifest in both directions and names a file that is missing, altered or added; it cannot regenerate the manifest there. `Launch-Strident.cmd` runs `guard_strident.py --integrity` on every start, which hashes the files the manifest lists and refuses an unexpected Python file; the manifest check covers the whole folder and adds the `SHA256SUMS.sig` verification.

[Verification](docs/verification.md) records the checks run for 3.3.44 and their limits; records from earlier builds are kept, clearly dated, in [verification history](docs/history/verification.md). Windows shortcuts, tray behavior, actual model speed and live account operations still require checks on the Windows computer.

## Source and licenses

The source was assembled from the Strident component of the supplied repaired package. Older standalone modules, legacy archiving tools, historical benchmark output, unused artwork, screenshots and the separate storefront/CurbSentry applications are excluded. Data-format imports remain for compatibility. No new upstream authorship comparison or legal clearance was performed.

Application source is covered by [LICENSE.md](LICENSE.md). Dependencies have their own licenses in `licenses/` and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). The active portrait and shortcut icon use supplied Strident artwork, which has separate ownership terms under LICENSE.md.

## Update the existing installation

Extract the package separately, run Apply-Strident-Update.cmd and select the existing folder containing main.py and .venv. If Strident is open from that folder the updater lists the processes and offers to close them. After the copy it checks the dependency pins, the file hashes, that `main` and the agent modules import headlessly, and one direct command against temporary data; the full test suite stays with the installer and CI. The updater backs up source, rolls source back on failure, reinstalling the dependency versions the installation had before the update. Files the new package no longer ships are removed and kept in the backup; settings and databases are never touched. Launch the selected folder and confirm the build and source folder in the task log header, for example `Strident.AI <version> | Source folder: ...`. The desktop shortcut points at the folder whose installer created it; starting a copy from any other folder prints the running and installed builds and folders first. After a successful update the updater checks the shortcut, names both folders when they differ, and offers to point it at the updated folder; a scripted update prints `Create-Desktop-Shortcut.cmd` instead of asking.

## Release signing

`SHA256SUMS.txt` carries a detached signature in `SHA256SUMS.sig` (RSA PKCS#1 v1.5, SHA-256), so a package cannot present a different manifest without a matching signature from a trusted release key. `release_key.json` ships the public key of the key that currently signs releases. It always names the key that signed the current release, even after rotation, and `Sign-Release.ps1` keeps it in step when you sign. The private key never leaves the release PC.

Signing a release, on the owner's PC:

```powershell
.\Verify-Manifest.cmd --write
.\Sign-Release.ps1
```

```powershell
.\Sign-Release.ps1 -Verify
```

The first time only, `-CreateKey` creates the private key (`release-key.private.xml`, which git ignores), writes `release_key.json`, and prints the key block published below. It signs nothing: add the key with `git add release_key.json`, rebuild the manifest with `Verify-Manifest.cmd --write`, then run `.\Sign-Release.ps1` and `.\Sign-Release.ps1 -Verify`. A signature made before that rebuild would not match the rebuilt manifest.

A clone can refuse such a commit before it is made: run `Enable-Commit-Check.cmd` once, and `check_commit_manifest.py` compares the staged files with `SHA256SUMS.txt` and its signature on every commit, refusing the commit and naming `Verify-Manifest.cmd --write` and `Sign-Release.ps1` when they disagree. CI checks the same thing after a push, so nothing skipped with `git commit --no-verify` lands unverified.

**Published release key**

```json
{"algorithm":"rsa-sha256","key_id":"strident-release-1","n":"b67196ddeed2677f96ce7b411424bf0f9e5be16c6d9c2ed1c12041c2257f802a18105fb0a0904e15adaa9f8f6fd3baa876d12bc56a27e5cedd82bb0b214f3f6ff6c6e2431e17d4046427ac12a9585a181e9a095b7faba626fc344037783e5b893f946827ea4eacdba20b483b8ca04e5815f11ace03971f12548abf9048d6e539b11abade509ca1420038d85894f463400c71ebdcbf0407e3a3be02869b2461eb79442929f933fc2b1c2d9c3bb66404ab0714a91c0de16b912693bf775c24ddf774726655b606a1e9c9e7de892b1f842ab82bb8877106fb44f217f1f179ccafbb9d6a551425f232ed0500bd1702b4bcd1c242dde2fb5ff0bd302d81db29c755c4c467bc3215350626e52ec30512d69730a2bf10f73c22b817e77a0333bafef3bdf26eb13b9d4643288367cf9356547ab323dd7361d66ead75459c76570d64a755ef21f6b35ccbd51bda56aecc049063aa7de6d867106688b37aca87e4d8885ce6ebe65c03a651c1e93a96357377f5f023a6e9380054088fc404c15dfd0eddae99","e":65537}
```

That key was created on December 3, 2026 (3072-bit RSA). The private half, `release-key.private.xml`,
stays on the release PC, is ignored by git and is never committed.

The update checks `SHA256SUMS.sig` against the key installed by the previous release - `release_key.json`. Once an installation has a key, its own `apply_update.py` - the copy the launch guard hashes - performs the check and the copy, so a patched updater inside a replaced package cannot skip it. A package signed by any trusted key is accepted; an unsigned package, a package signed by a key the installation does not trust, and a key under 2048 bits are all refused before any file is copied.

What that does and does not protect:

- It protects the update path: a tampered package is refused by installed code, but only as far as the installed key goes.
- It does not protect the first signed installation, which still trusts the key inside that same package, nor an installation whose `release_key.json` was replaced. Running any script from a download is running code from that download.

A new key is not accepted automatically: an installation accepts a package only from a key it already trusts, so a successor key has to arrive in a release signed by the key installations already have.

### Rotating the release key

A successor key takes over through a bridge release signed by the key installations already trust. On the release PC, create the successor (a non-default `-KeyFile` does not overwrite `release_key.json`, which keeps naming the current signer):

```powershell
.\Sign-Release.ps1 -CreateKey -KeyFile release-key-2.private.xml -KeyId strident-release-2
```

Then rebuild the manifest and sign that release with the current key, because it is the only key existing installations check:

```powershell
.\Verify-Manifest.cmd --write
.\Sign-Release.ps1 -KeyFile release-key.private.xml
.\Sign-Release.ps1 -Verify -KeyFile release-key.private.xml
```

That release carries the new `release_key.json`, so once it is installed, `release_key.json` names the successor and every later release can be signed with it. Signing with the successor rewrites `release_key.json` to name it (that file always names the key that currently signs releases), which needs one more manifest rebuild before the final signature:

```powershell
.\Verify-Manifest.cmd --write
.\Sign-Release.ps1 -KeyFile release-key-2.private.xml
.\Verify-Manifest.cmd --write
.\Sign-Release.ps1 -KeyFile release-key-2.private.xml
.\Sign-Release.ps1 -Verify -KeyFile release-key-2.private.xml
```

Rotate while the current key still works. A key that is already lost cannot sign the release that publishes its successor, so installations still on it can only be moved forward by reinstalling from a full package.

`verify_manifest.py`, `Verify-Manifest.cmd` and CI refuse a commit that ships `release_key.json` without a matching `SHA256SUMS.sig`, naming the signature rather than a stale manifest, so no key can land unsigned.

## Backing up and restoring the release key

The private key (`release-key.private.xml`) is the only secret in this process and exists only on the release PC. Back it up before any further release work, and test the restore before relying on it.

Backup (done once, then repeated whenever the key changes):
- Copy `C:\Users\crews\.strident-release\release-key.private.xml` to offline media (USB or other air-gapped storage). Do not store it in the repository, in cloud sync, or in chat.
- Record its SHA-256 alongside it: `bbd7600e89cf6830871c4e488d7167d008d6e20ce4f67999f3832bd142613291` (recompute with `sha256sum release-key.private.xml` after every change).
- A local staging copy was created at `C:\Users\crews\strident-release-backup\` during setup; move it to offline media and delete that folder so the key is not left on a second on-disk location.

Test the restore before you need it:
1. Copy the backup back to a temporary folder.
2. Run `sha256sum -c release-key.private.xml.sha256` and confirm it reports `OK`. A mismatch means the backup is damaged; do not use it.
3. Confirm the restored file signs and verifies: place it beside a test manifest, run `.\Sign-Release.ps1 -KeyFile release-key.private.xml` then `.\Sign-Release.ps1 -Verify -KeyFile release-key.private.xml`, and expect `OK: SHA256SUMS.sig matches SHA256SUMS.txt for key strident-release-1.`

Restore procedure (if the working key is lost):
1. Retrieve the offline backup and verify its SHA-256 against the value above.
2. Place the restored file at `C:\Users\crews\.strident-release\release-key.private.xml` (or pass its path with `-KeyFile`).
3. Run `.\Sign-Release.ps1 -Verify` in the repository to confirm the working key still signs the current manifest.
4. If the key is truly lost and no backup exists, the only forward path is a fresh key plus a full reinstallation for every copy still on the old key: create a new key with `-CreateKey`, rebuild and re-sign the manifest, and ship a full package (not an update) because no existing installation can verify a successor it never learned.


Check-Strident.cmd saves Downloads/Strident_Diagnostics.json with actual build/route evidence and a bounded text-only test of the exact selected model. Use --offline for no model calls or --command-file path.txt to inspect a supplied task route. The task text/history and keys are omitted from the diagnostic.

## Guarded recovery for a Windows copy that will not open

Use the [guarded recovery instructions](docs/guarded-recovery.md). Extract the updated package into a new folder, run Recover-Strident.cmd, then Launch-Strident.cmd there. This preserves existing user data and captures startup errors. It does not disable security tools or promise protection from all other software.
