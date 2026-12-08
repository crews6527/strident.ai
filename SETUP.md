# Setup and environment

Strident.AI is a Windows desktop assistant written in Python 3.12 with PyQt6. It talks to a
local [Ollama](https://ollama.com) server for model inference and never downloads a model or
contacts GitHub on startup. The pinned Python set is small — PyQt6, psutil, pypdf and pyaes —
so there is no PyTorch or TensorFlow install here, and no CUDA toolkit is required by this
project. GPU acceleration belongs to Ollama, which is installed separately (see
[Ollama](#ollama) and [GPU notes](#gpu-notes)).

## What the installer does

`Install-Strident.cmd` runs `Install-Strident.ps1` in this folder. The script:

1. refuses to continue unless the Windows `py` launcher exists, and prints `py -3.12`'s version;
2. creates `.venv` in the package folder with `py -3.12 -m venv .venv`;
3. refuses to reuse a `.venv` whose interpreter is not exactly Python 3.12;
4. installs the complete pinned set with `pip install --requirement requirements.txt`;
5. runs `pip check` and stops if the dependency set is inconsistent;
6. runs `verify_app.py` with temporary test data, so a broken build is not left installed;
7. creates the desktop shortcut (`Create-Desktop-Shortcut.ps1`).

Resulting layout:

| Path | Purpose |
| --- | --- |
| `.venv\Scripts\python.exe` | the only interpreter the launchers use (Mac: `.venv/bin/python`) |
| `requirements.txt` | the pinned dependency set, installed together |
| `guard_strident.py` | verifies the shipped file hashes, then starts `main.py` |

`Launch-Strident.cmd` runs `.venv\Scripts\python.exe -I guard_strident.py`, so the app starts in
isolated mode with no user site-packages, after the manifest check. Dependencies need internet
access during installation; the installed app does not.

## Windows

1. Install **Python 3.12, 64-bit**, from python.org with the Windows `py` launcher enabled.
2. Get the source into a folder that stays put, for example:

   ```powershell
   git clone --branch strident.ai https://github.com/crews6527/strident.ai.git C:\Users\<you>\strident-ai
   ```

3. Run the installer from that folder:

   ```powershell
   cd C:\Users\<you>\strident-ai
   .\Install-Strident.cmd
   ```

4. Start the app with the **Strident.AI** shortcut or `.\Launch-Strident.cmd`.

The shortcut records the folder path. If you move the folder later, run
`Create-Desktop-Shortcut.cmd` again. Double-click the `.cmd`, not `Create-Desktop-Shortcut.ps1`:
this PC has no `.ps1` file association, so double-clicking the `.ps1` does nothing.

Mac users run `bash Install-Strident.command` and then `bash Launch-Strident.command` in Terminal;
see [docs/desktop-recovery.md](docs/desktop-recovery.md). The `.command` files are bash scripts —
pasting one into PowerShell only produces parse errors.

### If PowerShell blocks a script

Windows may refuse to run an unsigned `.ps1`. Every `.cmd` wrapper already passes
`-ExecutionPolicy Bypass` for its own script; to run one directly, use the same form:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "C:\Users\<you>\strident-ai\Tag-Strident-Release.ps1" -DryRun
```

## Ollama

The app is a client only. It accepts a local HTTP endpoint and never starts, installs or
reconfigures Ollama.

1. Install Ollama with its own Windows installer and leave it running (it serves
   `http://127.0.0.1:11434`, the app's default). Confirm with `ollama list`.
2. Pull a model you have room for, for example:

   ```powershell
   ollama pull qwen3.5:2b
   ```

3. In **Settings**, press **Refresh installed models** and choose the **exact** installed name
   under **Model (exact name)**. The display label with a file size (`qwen3.5:2b · 1.9 GB`) is
   rejected; enter `qwen3.5:2b`. Press **Test writing model**, then **Save settings**.
4. **Writing model (blank uses task model)** is optional. When set it answers writing requests
   while the task model handles tool and coding work.

Helpers that check the model without changing settings:

| Command | What it does |
| --- | --- |
| `Test-Ollama.cmd` | Runs `diagnose_ollama.py`: prints the address, selected model and waits, then `PASS` with a short reply or `FAILED` with the last stage. It never substitutes another model. |
| `Configure-Fast-Writing.cmd` | Tests up to two installed models of 1.5 GB or less and saves the first that replies as the writing model, after backing up `config.json`. It downloads nothing. |

The app requires Ollama on a loopback address. A remote Ollama host, a URL with a path, or
embedded credentials is rejected when settings are loaded or saved (see [CONFIG.md](CONFIG.md)).

## GPU notes

- This project never touches the GPU itself. Ollama's installer chooses the acceleration
  backend (CUDA on NVIDIA, ROCm on AMD, Metal on Apple silicon) and manages VRAM. Nothing here
  needs a CUDA toolkit, cuDNN, or a hand-built driver — keep the vendor GPU driver current and
  use Ollama's own build.
- A cold model load competes with everything else on the machine for VRAM and RAM. If the model
  does not fit in VRAM, Ollama runs part of it on the CPU: replies still arrive, just slower.
  That is why the shipped first-response wait is 240 seconds (`model_timeout`) rather than a few
  seconds. Raise it only when a check shows a slow but progressing load, never to hide a model
  that is not installed or not answering.
- **Model loaded after reply** (`keep_alive`, default `1m`) frees the model's memory one minute
  after a reply. `5m` keeps it resident for repeated work; `0` unloads immediately.
- Strident runs one task at a time, so it does not queue parallel requests at the GPU. A
  separately started image service (AUTOMATIC1111) shares the same VRAM; see
  [docs/generative-capabilities.md](docs/generative-capabilities.md).

## Verify, update and recover

| Command | Purpose |
| --- | --- |
| `Check-Strident.cmd` | `diagnose_install.py`: build, paths, dependencies, configuration and model evidence, including whether the model is resident in VRAM. |
| `Verify-Idle.cmd` | `verify_idle.py --seconds 30`: confirms idle CPU and no model traffic while the window is open. |
| `Verify-Manifest.cmd` | `verify_manifest.py`: in a git checkout, compares `SHA256SUMS.txt` with the tracked tree and lists a missing, extra, altered or untracked file; `--write` regenerates it in the committed order and refuses while a shipped file is still untracked. In an installed copy, with no git, it compares the folder with the shipped manifest in both directions and names a file that is missing, altered or added. Both modes check `SHA256SUMS.sig`. |
| `Launch-Strident.cmd` | `guard_strident.py`: hashes the files `SHA256SUMS.txt` lists, refuses an unexpected Python file, then starts the app in an isolated interpreter. `guard_strident.py --integrity` runs the file check alone, which is why the launcher refuses a changed copy before any dependency loads. |
| `Live-Test.cmd` | Starts the real server with isolated `.live-test` data for account and preview checks. |
| `Recover-Strident.cmd` | Rebuilds a broken `.venv` in this folder. Refuses while this copy is running. |
| `Sign-Release.ps1` | Signs `SHA256SUMS.txt` into `SHA256SUMS.sig` with the owner's private key, or verifies it with `-Verify`. `-CreateKey` makes the key once and writes the public `release_key.json` (which always names the key that currently signs releases), and signs nothing: run `git add release_key.json` and `Verify-Manifest.cmd --write`, then the script without `-CreateKey`. `-AddKey` adds a successor key's public half to `release_keys.json` so a later release can be signed with it, and signs nothing either; it leaves `release_key.json` naming the current signer. Signing with the successor afterwards rewrites `release_key.json` to name it, so that release needs one more `Verify-Manifest.cmd --write` before the final signature. The release that publishes the set must be signed with the key installations already trust. |
| `Verify-Release-Download.cmd` (`Verify-Release-Download.command` on Mac) | `verify_release_download.py`: takes the downloaded `.zip` and the release tag, reads the `SHA256:` line from that tag's annotated message - from the checkout with `git cat-file tag`, otherwise from GitHub through `gh api` or the public API - and compares it with the file without extracting anything. It exits 0 when they match, 1 when they do not, and 2 when the check could not be made; a mismatch prints both hashes and says not to extract or run anything from the file, that a `SHA256SUMS.txt` inside the folder cannot settle it because it arrived in the same download, to download the asset again from the release URL, and to report it if a fresh download still differs. Needs Python 3, not the app's `.venv`. |
| `Enable-Commit-Check.cmd` | Points this clone at `.githooks/pre-commit`, so `check_commit_manifest.py` compares the files staged for a commit with `SHA256SUMS.txt` and its signature and refuses the commit when they disagree, naming the file and the two commands that fix it. It reads the index rather than the working tree, so a file staged and then edited again is still caught. It lives in a dot folder, so the hook is not part of the shipped package. `git config --local --unset core.hooksPath` removes it; `git commit --no-verify` skips it for one commit, and CI checks the pushed tree either way. |
| `Tag-Strident-Release.ps1` | Creates and pushes the annotated release tag at the newest commit that reports the version and carries a matching release signature, or, before a key ships, the commit that set the version. Once the checkout ships a release key (`release_key.json` or `release_keys.json`) it stops and names the commit when no commit for the version verifies, rather than tag an unsigned commit; the signature result is recorded in the tag message, and `-DryRun` and `-VerifySignature` tag nothing. It also builds `dist\strident-ai-<version>.zip` from that commit with `git archive`, and puts its SHA-256 in the tag message, so the tag records the exact archive a customer downloads. `SHA256SUMS.txt` covers the source tree, not that download; `-ArchiveDir` moves the output. A real run then publishes that ZIP as the GitHub release asset for the tag with `gh`, puts its SHA-256 in the release notes, reads the asset back from `gh api` and compares its digest and size, and prints the download URL; a re-run uploads nothing when the asset already matches, and an asset with different bytes is never replaced. It stops before tagging when `gh` is missing, or when the remote is not on github.com and no `-RepoSlug owner/repo` says which repository receives it. |
| `tests\tag_signature_smoke.ps1` | Shows the tag script refusing an unsigned or stale manifest. Builds a scratch repository; creates no tag and pushes nothing. |
| `Apply-Strident-Update.cmd` | Updates an installed copy from a separately extracted package, with backup and rollback. Offers to close a Strident that is still open from that folder. After the copy it checks the dependency pins, `guard_strident.py --integrity`, that `main` and the agent modules import headlessly, and one direct command against temporary data; the full suite runs in the installer and CI. Removes source files the new manifest no longer lists; the backup holds them. A rollback also reinstalls the dependency versions the installation had before the update. |

The automated suite runs from the package folder:

```powershell
.\.venv\Scripts\python.exe run_suite.py
```

`run_suite.py` runs the same discovery as `python -m unittest discover -s tests -v` and
restarts its timer each time a test ends: whatever is still running five minutes later
prints `Timeout` and the stack of every thread, again five minutes later if it stays
stuck, so a suite that hangs in CI shows where it stopped instead of ending silently at
the job timeout. Restarting per test rather than timing the whole run means a genuinely
slow suite reports nothing, and it keeps the class and module fixtures (`setUpClass`,
`setUpModule`) inside the timed window, where no test is running to be named.
`--hang-seconds` sets that limit, and `-s` and `-p` choose another folder or pattern. A run
that discovers no tests exits non-zero and says which folder and pattern found nothing,
so a renamed folder cannot pass as a clean run.

Every run ends by naming the tests it skipped and why. `--expect-skips` takes the ids the
platform is allowed to skip: a new skip, or one of those starting to run, fails the run
with both sides named, so a platform path that quietly loses its coverage cannot hide in
an `OK (skipped=3)` line. The verify workflow passes the list for each operating system.
The plain `discover` command still runs the same tests, without the watchdog or the skip
check.

A clone can refuse a stale manifest before the commit exists:

```powershell
.\Enable-Commit-Check.cmd
```

That runs once per clone and makes every commit check the staged tree against `SHA256SUMS.txt` and `SHA256SUMS.sig` first.

Passing these checks does not verify your installed model or your machine's GPU behaviour; use
`Test-Ollama.cmd` and a real task for that.
