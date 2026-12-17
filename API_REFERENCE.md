# Loopback console API

The authenticated browser console is served by `pcs_agent/server.py` (`ConsoleServer`), started
by `Live-Preview.cmd` / `start_preview()` in `pcs_agent/preview.py`. It binds `127.0.0.1` only —
`preview_port`, default 8765 — and Tailscale Serve supplies the private HTTPS name for a phone.
There is no in-process TLS and no public endpoint: requests from another machine reach it only
through that Tailscale Serve mapping.

Everything here was checked against `pcs_agent/server.py`, `pcs_agent/auth.py` (accounts,
sessions, rate limits) and `pcs_agent/trace.py` (tasks and events).

## Rules that apply to every request

| Rule | Behavior |
| --- | --- |
| Binding | `127.0.0.1:<preview_port>`. The server refuses to start unless `preview_key` is at least 32 characters. |
| Host allowlist | The `Host` header without its port must appear in `preview_hosts`; otherwise **403** (`Host is not allowed…`). A missing `Host` header fails this check. |
| Origin | If an `Origin` header is present, its scheme must be `http`/`https` and its host must equal the `Host` header, otherwise **403** (`Origin is not allowed.`). |
| Methods | `GET` and `POST` only. `POST` bodies are a JSON object of at most 65,536 bytes; a body of 0 bytes or more than that is **413**. |
| Response headers | `Cache-Control: no-store`, `X-Robots-Tag: noindex, nofollow`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, a strict CSP allowing only same-origin scripts/styles, and `Strict-Transport-Security` whenever `Host` is not `localhost`/`127.0.0.1`. |
| Errors | `{"error": "…"}` with `400` invalid values, `401` not signed in, `403` host/origin/CSRF/role refusal, `404` unknown route or task, `413` body size, `429` rate limit **or a failed login**, `500` unexpected failure. |
| Concurrency | `GET` and `POST` handlers are serialized by a server lock. Tasks themselves run in worker processes, so a long model call does not block status polling. |

### Authentication and sessions

| Mechanism | Details |
| --- | --- |
| Session cookie | `strident_session=<token>` set by login/bootstrap: `HttpOnly; SameSite=Strict; Path=/; Max-Age=28800` (8 hours) plus `Secure` when `Host` is not loopback. Only a SHA-256 hash of the token is stored in `accounts.sqlite3`. |
| CSRF | Every `POST` on an API route must send `X-Strident-CSRF` equal to the `csrf` value returned by `/api/me` or by login. Missing or wrong → **403** (`Invalid request token.`). |
| Legacy desktop key | `Authorization: Bearer <preview_key>` is accepted **only until the first administrator exists**, and is treated as an administrator with no CSRF token (exempt from the CSRF check). Once an admin exists it is ignored. |
| Roles | `admin` may call every route. `user` may call only `/api/me`, `/api/logout`, `/api/change-password`, `/api/tasks`, `/api/events`, `/api/cancel`, `/api/retry`, `/api/export`, `/api/delete-account`; any other API route returns **403** (`Administrator access required.`). A member request is served from that member's own runtime and `data_dir` (`<data_dir>/members/<id>`). |
| Rate limits | Each `POST` by an authenticated account counts against 60 requests per 60 seconds. Login adds 60 attempts per IP and 10 per username per 900 seconds; bootstrap allows 10 attempts per 900 seconds. Exceeding a limit returns **429**. |

`POST /api/login` and `POST /api/bootstrap` additionally require the headers
`X-Strident-Request: 1` and `Content-Type: application/json`; without both, the answer is **403**
(`Use the login form.`).

## Routes

| Method and path | Who | Request | Response |
| --- | --- | --- | --- |
| `GET /api/me` | any session | — | `200` `{id, username, role, csrf}` |
| `GET /api/tasks` | any session | — | `200` task rows, newest first, up to 100 |
| `GET /api/events?task=<id>&after=<seq>` | any session | query: task id, last seen `seq` (default `0`) | `200` event rows after `seq`, up to 500 |
| `GET /api/export` | any session | — | `200` support transcript (see below) |
| `GET /api/config` | admin | — | `200` editable settings only |
| `GET /api/models` | admin | — | `200` Ollama version and installed models |
| `POST /api/login` | no session | `{username, password}` | `200` `{id, username, role, csrf}` + cookie |
| `POST /api/bootstrap` | no session | `{key, username, password}` | `200` account + cookie (creates the first admin) |
| `POST /api/logout` | any session | `{}` | `200` `{ok: true}`, cookie cleared |
| `POST /api/change-password` | any session | `{current_password, new_password}` | `200` `{ok: true}`, all sessions revoked |
| `POST /api/users` | admin | `{username, password}` | `201` `{id, role: "user"}` |
| `POST /api/delete-account` | member only | `{confirmation: "DELETE"}` | `200` `{ok: true}`, cookie cleared |
| `POST /api/tasks` | any session | `{prompt}` | `202` `{id}` |
| `POST /api/cancel` | any session | `{id}` | `200` `{ok: true}` |
| `POST /api/retry` | any session | `{id}` | `202` `{id}` of the new task |
| `POST /api/test-model` | admin | `{}` | `202` `{id}` for the `/testmodel` task |
| `POST /api/config` | admin | `{key: value, …}` | `200` `{ok: true}` |

Static pages need the host allowlist but no login: `GET /` (`web/index.html`), `/app.js`,
`/style.css`, and `/privacy`, `/terms`, `/accessibility`, which render the matching file from
`docs/` as escaped HTML.

### `POST /api/login`

`{username, password}`. Usernames are compared case-insensitively; the password must be 15–256
characters. A wrong username, wrong password or malformed credential raises `PermissionError`,
so the answer is **429** `Request denied or rate limit reached.`, not `401` — the two cases are
deliberately indistinguishable and count against the login limits. On success the response body
is the account and the `Set-Cookie` header carries the session.

### `POST /api/bootstrap`

Creates the first administrator. Requires `key` equal to the configured `preview_key` and works
only while no administrator exists; otherwise **403** (`Use administrator login, or the desktop
key before initial setup.`). A successful call creates the `admin` account and logs it in, so the
response and cookie are the same as `/api/login`. Username: 3–64 characters of letters, digits,
`.`, `_`, `-`. Password: 15–256 characters. `Setup-Admin.cmd` is the desktop equivalent.

### `POST /api/users`

Administrator only. Creates a `user` account with the same username and password rules as
bootstrap. Returns `201` with the new account id; that member then signs in through
`/api/login` and works in an isolated runtime and data folder. Members cannot read host settings,
host files, custom apps, store integrations or other members' tasks.

### `POST /api/change-password`

Verifies `current_password` through the normal login path, then sets `new_password` (15–256
characters), revokes every session for that account and clears the cookie. A legacy desktop-key
request has no account row behind it, so it cannot use this route and its attempt ends as
**429**.

### `POST /api/delete-account`

Members only: an administrator account gets **403** (`Administrator deletion requires an
operator migration.`). The body must be exactly `{confirmation: "DELETE"}`. The handler closes
that member's runtime, removes `<data_dir>/members/<id>`, deletes the account, its sessions and
its task database along with it, and clears the cookie, so the data cannot be recovered
afterwards.

### `GET /api/tasks`

Returns task rows straight from `task-traces.sqlite3`, newest first, limited to 100:

```json
{"id": "1a2b3c4d", "prompt": "open netflix", "status": "complete",
 "created": 1798765432.1, "updated": 1798765434.6,
 "result": "…", "error": "", "parent": null}
```

`status` is one of `queued`, `running`, `complete`, `answered`, `partial`, `needs_attention`,
`failed`, `cancelled`, `interrupted`. A run that is cut off by an application stop is marked
`interrupted` on the next startup; it is never replayed automatically.

### `GET /api/events`

`task=<id>` selects the task and `after=<seq>` returns only rows with a larger `seq`, up to 500,
so a client polls by keeping the last `seq` it saw. An unknown task is **404**. Each row is:

```json
{"seq": 41, "task": "1a2b3c4d", "created": 1798765433.2, "kind": "result",
 "payload": {"status": "complete", "summary": "…", "reply": "…", "evidence": []}}
```

`kind` is the runtime's event type — `queued`, `delta`, `model_progress`, `tool`, `result` and
similar — and `payload` is that event's JSON object. The bundled client skips `delta` and
`model_progress` rows, which exist to show streaming progress, and stops paging when a batch is
smaller than 500.

### `GET /api/export`

Returns a support transcript for the signed-in account's runtime:

```json
{"format": "Strident support transcript v1",
 "tasks": [ … ], "events": [ … ],
 "privacy": "Contains task text, website content, local paths and outputs. …"}
```

It contains every task and event, not an excerpt, so review it before sharing. It includes no
configuration values, passwords or session tokens.

### `GET /api/config` and `POST /api/config`

`GET` returns only the editable keys: `image_url`, `workspace`, `store_url`, `model`,
`text_model`, `num_ctx`, `num_predict`, `model_timeout`, `task_timeout`, `max_task_seconds`,
`keep_alive`. `POST` accepts any subset of those and rejects anything else with **400**
(`Unsupported setting.`). It also refuses with **400** while any task is `queued` or `running`,
so a running task never changes settings underneath itself. A valid body is merged into the
configuration, validated with `pcs_agent/config.py:validate`, has its workspace folder created,
is saved atomically to `config.json`, and is applied to the live runtime. See
[CONFIG.md](CONFIG.md) for each key's type, range and default.

### `GET /api/models`

Returns `Ollama(config).inspect()` for the configured local endpoint: the Ollama version and the
installed models with their reported sizes. It is a metadata call; it does not load or generate
from a model. An unreachable Ollama server is reported as **500**, not as an empty list.

### `POST /api/tasks`, `/api/cancel`, `/api/retry`, `/api/test-model`

- `/api/tasks` with `{prompt}` queues work and answers `202` with the task id. The prompt must be
  a non-empty string of at most 12,000 characters (**400** otherwise). Twenty unfinished tasks
  already in the queue is a **500** (`Queue has 20 pending tasks…`), because the refusal comes
  from the runtime rather than the request.
- `/api/cancel` with `{id}` asks the worker to stop and answers `200` immediately; the task then
  ends as `cancelled` with its evidence retained. An unknown id is **404**.
- `/api/retry` with `{id}` submits the same prompt as a new task and answers `202` with the new
  id. A task that is still `queued` or `running` is **400** (`Task is still active.`).
- `/api/test-model` with `{}` submits the `/testmodel` command and answers `202` with its id;
  the result arrives through `/api/events` like any other task. `Test-Ollama.cmd` runs the same
  probe from the desktop without starting the console.

## Example: the desktop-key window before first setup

```bash
curl -s -H 'Authorization: Bearer <preview_key>' http://127.0.0.1:8765/api/me
curl -s -H 'Authorization: Bearer <preview_key>' http://127.0.0.1:8765/api/tasks
```

After the first administrator exists, use the console UI (or a session cookie plus
`X-Strident-CSRF` for a `POST`). The key is still required to start the server, but it no longer
authenticates API calls, which is why the console shows a login form.

## Not part of this API

There is no route for accounts administration beyond member creation, no password-recovery flow,
no upload endpoint, no cross-account listing and no public/hosted operation. Database files and
the workspace are not served; `/api/export` is the only bulk read, and it is scoped to the
caller's runtime.
