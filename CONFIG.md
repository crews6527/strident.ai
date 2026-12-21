# Configuration reference

All settings live in one JSON file. There is no `.env` and no `config.yaml`, and the shipped
keys contain no third-party API credentials — the only secret field is `preview_key`. Model
access is a local Ollama address, and model installation is described in [SETUP.md](SETUP.md).

## Where the file is

| Platform | Path |
| --- | --- |
| Windows | `%LOCALAPPDATA%\PromptCopyStudioAgent\config.json` |
| macOS / Linux | `~/.local/share/PromptCopyStudioAgent/config.json` |

Every command, shortcut and check reads that one path (`pcs_agent/config.py:config_path()`).
The file is created on the first save from Settings; until then the defaults below apply.
The folder it sits in is also the default `data_dir`. `config.json` is personal data: it is not
part of the shipped package, is never hashed into `SHA256SUMS.txt`, and should stay out of bug
reports.

## How it is read and written

- `load()` parses the file as a JSON object, fills missing keys from `DEFAULTS`, validates
  every value, and returns only the known keys — unrecognised keys are dropped.
- `save()` validates first, writes a temporary file in the same folder, sets mode `0600`, then
  replaces `config.json` in one step, so a crash cannot leave a half-written file.
- An invalid value is reported instead of being silently repaired: the app and
  `Check-Strident.cmd` name the key that failed. Fix the file or save from Settings.
- `schema_version` must be `1`. `settings_revision` records shipped-default migrations and must
  be `1`, `2` or `3`.

### One-time default migrations

`load()` moves only the *former shipped defaults*, once each, so a slow cold model load and a
too-small context are not reported as faults. A value you chose yourself is kept.

| Revision | Former default | Current default |
| --- | --- | --- |
| below 2 | `model_timeout` 45 | 240 |
| below 2 | `task_timeout` 60 | 300 |
| below 2 | `num_ctx` 4096 | 8192 |
| below 2 | `num_predict` 512 | 1024 |
| below 3 | `model_timeout` 120 | 240 |
| below 3 | `task_timeout` 180 | 300 |

A former assistant name `Studio` is also changed to `Strident`.

## Keys

### Model connection

| Key | Default | Accepted values | Settings label |
| --- | --- | --- | --- |
| `ollama_url` | `http://127.0.0.1:11434` | `http` only, host must be `127.0.0.1`, `localhost` or `::1`, no path, credentials, query or fragment | **Local Ollama** |
| `model` | empty | exact installed tag, up to 150 characters, no ` · ` size label | **Model (exact name)** |
| `text_model` | empty | same rules; blank means writing requests use `model` | **Writing model (blank uses task model)** |
| `image_url` | `http://127.0.0.1:7860` | `http` only, host must be the literal `127.0.0.1` or `::1`, no path or credentials | not on the Settings page |
| `keep_alive` | `1m` | `0`, `30s`, `1m`, `5m` | **Model loaded after reply** |

`model` and `text_model` must be the real Ollama tag. The dialog lists models with a file size
(`qwen3.5:2b · 1.9 GB`); enter `qwen3.5:2b`. `image_url` points at a separately started
AUTOMATIC1111-compatible service; the app never launches or installs it.

### Generation limits and waits

| Key | Default | Range | Settings label |
| --- | --- | --- | --- |
| `num_ctx` | `8192` | 1024–32768 | **Context tokens** |
| `num_predict` | `1024` | 64–4096 | **Maximum reply tokens** |
| `num_thread` | `min(8, CPU count)` | 1–32 | **Inference CPU threads** |
| `request_timeout` | `15` | 2–120 | **Network read timeout (seconds)** |
| `model_timeout` | `240` | 2–600 | **First model response wait (seconds)** |
| `task_timeout` | `300` | 5–600 | **Worker inactivity deadline (seconds)** |
| `max_task_seconds` | `900` | 5–3600 | **Overall task ceiling (seconds)** |

The three waits bound different things, which is why raising one does not fix the others:
`request_timeout` is a metadata/read call, `model_timeout` covers the first generated frame
(including a cold model load), `task_timeout` is renewed by real progress from the model or a
tool, and `max_task_seconds` is an overall ceiling that is never renewed. `num_thread` matters
only when Ollama runs on the CPU; with a GPU-resident model it does little.

### Paths and folders

| Key | Default | Rules | Settings label |
| --- | --- | --- | --- |
| `workspace` | `~/Documents/PromptCopyStudio` | absolute path | **Workspace folder** |
| `data_dir` | `%LOCALAPPDATA%\PromptCopyStudioAgent` | absolute path | not on the Settings page |
| `instagram_folder` | empty | absolute path when set | **Instagram content folder** |
| `curbsentry_bridge` | empty | absolute path to the CurbSentry connection file when set | not on the Settings page |
| `apps` | `{}` | name → absolute `.exe`/`.com` path; scripts are refused | **Custom apps: name to absolute .exe path (JSON)** |

`workspace` holds your projects, exports and reports. `data_dir` holds the app's own local
state — saved products, website audits, saved agent teams, search results and the CurbSentry
seen list. Keep both outside the package folder so updates never touch them.

### App, store and local console

| Key | Default | Rules | Settings label |
| --- | --- | --- | --- |
| `assistant_name` | `Strident` | 1–60 characters | **Agent display name** |
| `store_url` | `https://promptcopystudio.42web.io` | `http`/`https` with a host, no credentials | **Store website** |
| `preview_port` | `8765` | 1024–65535 | not on the Settings page |
| `preview_hosts` | `["127.0.0.1", "localhost"]` | non-empty list of exact hostnames, no ports or paths | not on the Settings page |
| `preview_key` | empty | empty, or at least 32 characters | not on the Settings page |

`preview_key` is the access key for the local browser console and is the only secret in the
file; keep it private. `Enable-Phone.cmd` generates one with `secrets.token_urlsafe(32)`, adds
your Tailscale `.ts.net` hostname to `preview_hosts` and starts `tailscale serve` on
`http://127.0.0.1:<preview_port>`; `Enable-Phone.cmd --disable` turns that off again.

### Offline use

| Key | Default | Accepted values | Settings label |
| --- | --- | --- | --- |
| `work_offline` | `false` | `true` or `false` (JSON boolean) | **Work offline** |

When `work_offline` is `true`, the console shows a `LOCAL ONLY` status and blocks tools that
use the internet: `search_web`, `read_web`, `check_web`, `weather`, `open_url`, `open_store`,
`store_website`, `website_audit`, `website_links`, `store_audit`, `store_export_listing`,
`gumroad_products` and the website compliance route. A blocked request returns a clear message
that points to Settings. The browser and phone console Settings page has the
same toggle, shows the same `LOCAL ONLY` status, and returns the same blocked-tool message.
Local tools, the local Ollama model, files, memory and drafts keep working.

### Local voice

| Key | Default | Accepted values | Settings label |
| --- | --- | --- | --- |
| `speak_replies` | `false` | `true` or `false` (JSON boolean) | **Speech output** |

Voice input and speech output use only the local Windows speech components (`System.Speech`).
**Start voice input** starts microphone dictation with the local Windows speech recognizer;
**Stop voice input** stops it. **Speak reply** reads the latest reply with the local Windows
speech synthesizer. When `speak_replies` is `true`, each completed reply is read aloud too.
No cloud voice service is used, and no microphone is active until you press Start voice input.

### Version markers

| Key | Default | Rules |
| --- | --- | --- |
| `schema_version` | `1` | must be exactly `1` |
| `settings_revision` | `3` | `1`, `2` or `3`; gates the one-time default migrations |

## Editing by hand

Close Strident first, then edit `config.json` as a JSON object, for example:

```json
{
  "schema_version": 1,
  "settings_revision": 3,
  "ollama_url": "http://127.0.0.1:11434",
  "model": "qwen3.5:2b",
  "work_offline": false,
  "speak_replies": false,
  "num_ctx": 8192,
  "workspace": "C:\\Users\\you\\Documents\\PromptCopyStudio"
}
```

Windows paths need doubled backslashes. Anything you leave out keeps its default. Validate the
result before relying on it:

```powershell
.\.venv\Scripts\python.exe -I guard_strident.py --check
```

Settings changes made in the app are the safer route: they are validated on save and the
older values are what the app is running with until you press **Save settings**.

## Backups written by setup commands

| File | Written by |
| --- | --- |
| `config-before-writing-<timestamp>.json` | `Configure-Fast-Writing.cmd` |
| `config-before-phone.json` | `Enable-Phone.cmd` |

Both sit beside `config.json`. They contain the same personal values, so treat them the same
way: keep them out of releases and support tickets.
