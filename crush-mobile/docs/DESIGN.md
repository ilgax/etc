# Crush Mobile: Native Android Client Design

Status: **Draft for review** (no code yet)
Target: Android, Kotlin + Jetpack Compose
Upstream reference: `charmbracelet/crush` @ `5cec164` (2026-12-03)

---

## 1. Goal

A native Android app for [Crush](https://github.com/charmbracelet/crush) with two ways to run:

| Mode       | Where the agent runs                      | What the phone does                         |
| ---------- | ----------------------------------------- | ------------------------------------------- |
| **Local**  | On the phone, in a bundled `crush server` | Renders UI, starts and stops the server     |
| **Remote** | On a workstation or server you own        | Renders UI over a secure link to that host  |

Both modes use the same UI and the same client code. Only how the app reaches the server changes.

## 2. Key finding: Crush already has a client/server API

Crush ships an experimental **client/server mode** (`internal/server`, `internal/backend`, `internal/proto`, docs in `docs/server/`):

- `crush server --host <addr>` runs the agent, LSPs, MCP servers and the session DB headless.
- Clients speak **HTTP/1.1 + JSON**, and receive live updates over **Server-Sent Events** at `GET /v1/workspaces/{id}/events`.
- The server can describe its own API: `GET /v1/docs/openapi.json`.
- The TUI itself is just one such client (`internal/workspace/client_workspace.go`), and so is `crush run` (`internal/cmd/run.go`).
- Listens on `unix://` (default), `tcp://` / `http://`, or `npipe://`.
- Upstream already cross-compiles **`android/arm64`** with `CGO_ENABLED=0` (see `.goreleaser.yml`). SQLite is pure Go (`ncruces/go-sqlite3` wasm / `modernc`), and the shell tool uses `mvdan.cc/sh`, so there is no C toolchain dependency.

**Consequence:** we don't need to fork Crush or write a custom bridge. The Android app is a **Kotlin client for the existing Crush server API**. "Local" means running that same server on the phone.

## 3. Architecture

```
┌──────────────────────── Android app ────────────────────────┐
│  UI (Compose)                                               │
│   ├─ Connections   ├─ Workspaces   ├─ Sessions              │
│   └─ Chat (stream, tool calls, diffs, permission sheets)    │
│                      │                                      │
│  Domain / state (ViewModels, StateFlow)                     │
│                      │                                      │
│  CrushClient (Kotlin)  ← generated from openapi.json        │
│   ├─ REST (OkHttp/Ktor)                                     │
│   └─ EventStream (SSE, reconnect + refetch)                 │
│                      │                                      │
│  Transport (pluggable)                                      │
│   ├─ LocalTransport ──► unix socket in app files dir        │
│   └─ RemoteTransport ─► SSH tunnel │ VPN │ TLS proxy        │
│                                                             │
│  LocalServerService (foreground service)                    │
│   └─ exec libcrush.so server --host unix://…                │
└─────────────────────────────────────────────────────────────┘
                 │ remote
                 ▼
     ┌───────────────────────────┐
     │ host: crush server        │
     │   --host unix://… (SSH)   │
     │   or tcp://127.0.0.1:…    │
     └───────────────────────────┘
```

### 3.1 Modules (Gradle)

| Module            | Contents                                                                         |
| ----------------- | -------------------------------------------------------------------------------- |
| `:app`            | Activity, navigation, DI wiring                                                  |
| `:core:api`       | Kotlin models + REST client generated from `openapi.json`, plus the SSE event decoder |
| `:core:transport` | `Transport` interface, local socket, SSH tunnel, plain HTTP(S)                   |
| `:core:data`      | Repositories, connection profiles (DataStore), secrets (Android Keystore)        |
| `:feature:*`      | `connections`, `workspaces`, `sessions`, `chat`, `settings`                      |
| `:local-runtime`  | Bundled `crush` binary, foreground service, process supervision                  |

### 3.2 Protocol use (from `docs/server/02-api.md`)

Lifecycle the client must implement:

1. Generate one `client_id` (UUID) per app process. Never reuse a retired one.
2. `POST /v1/workspaces {path, client_id}` → workspace `id`.
3. Open SSE `GET /v1/workspaces/{id}/events?client_id=…` **within 30 s**.
4. `POST /v1/workspaces/{id}/current-session` when the user opens a session, so permission prompts and questions are routed to this client.
5. Send a prompt with `POST /v1/workspaces/{id}/agent {session_id, run_id, prompt, attachments?}`, which returns `202`. Match `run_complete.run_id`.
6. Cancel with `POST /v1/workspaces/{id}/agent/sessions/{sid}/cancel`.
7. On exit, call `DELETE /v1/clients/{client_id}`.

Event handling rules that matter for mobile:

- A `message` event carries the **whole** message on every update. Replace it by ID; don't append.
- **No replay and no keepalives.** After any reconnect, refetch the session list and the open session's messages.
- `404` on a workspace means it's gone: re-`POST /v1/workspaces` and swap the ID.
- Detach grace is **10 s** (`CRUSH_SERVER_DETACH_GRACE`). Backgrounding the app on a server that a client auto-started would close the workspace and cancel the run. Mitigations are in §5.
- Permission grant: post the **entire** request object back with `action: allow | allow_session | deny`.
- Also handle: `question_batch_request` (yes_no / single / multi / free_text), `pinentry_prompt_request`, `ssh_prompt_request`, `tool_progress`, `file`, `lsp_event`, `mcp_event`.

## 4. Local mode (on-device)

### 4.1 Running the binary

- Build `crush` for `android/arm64` (upstream target). We can't download it at runtime on Play-distributed builds, so we ship it in the APK as `jniLibs/arm64-v8a/libcrush.so`, with `useLegacyPackaging = true` so it is extracted into `nativeLibraryDir`.
  - Why: since targetSdk 29, Android forbids `exec` of files in app-writable dirs (W^X). `nativeLibraryDir` is the sanctioned executable location.
- Started by a **foreground service** (`specialUse` / `dataSync` type) so long agent runs survive the app being backgrounded.
- Command: `libcrush.so server --host unix://$filesDir/crush.sock`, with `HOME`, `XDG_*`, `CRUSH_DATA_DIR` and `TMPDIR` pointed at app-private dirs.
- The server is started by us ("by hand" in Crush terms), so it **doesn't idle-exit and keeps workspaces open** when SSE drops. That's exactly what mobile needs.
- The client connects to the unix socket with `LocalSocket` or a custom OkHttp `SocketFactory`. No TCP port is opened, so no other app can reach it.

### 4.2 What works and what doesn't on-device

| Works                                           | Limited / doesn't work without extra setup                   |
| ----------------------------------------------- | ------------------------------------------------------------ |
| Chat, sessions, SQLite history                  | External commands (`git`, `go`, `npm`, `rg`, …) aren't on Android |
| Built-in file tools (view/edit/write/glob/grep) | LSPs (need the language toolchain)                           |
| `mvdan/sh` builtins                             | MCP servers that are local executables                       |
| HTTP MCP servers, remote LLM providers          | Anything needing root                                        |

Options for a usable toolchain on-device (**open decision, see §8 Q2**):

- **A. Termux integration**: projects live in Termux storage. The agent's shell commands go to Termux through its `RUN_COMMAND` intent, or Crush runs inside Termux and the app connects to its socket. Full Linux userland, but the user has to install Termux.
- **B. Bundled minimal userland**: ship BusyBox plus a static `git` (e.g. via `libgit2`/`go-git`). Self-contained, but the APK grows and is never complete.
- **C. Chat/edit only**: no external commands, and the app shows a banner saying so.

### 4.3 Project files on-device

Workspaces need a real filesystem path the Crush process can read. Candidates: the app-private `filesDir/projects/…` (clone or import into it), or a Termux home (with A). Android's SAF `content://` URIs **can't** be used directly by a native process.

### 4.4 Offline

The agent needs an LLM. For it to work with no internet on-device, the provider has to be local. Candidates are an on-device model server (llama.cpp / Ollama under Termux, which Crush supports as an OpenAI-compatible provider) or a LAN host. **This needs your input, see §8 Q1.**

## 5. Remote mode

The Crush server has **no authentication** ("Anyone who can reach it can do anything you can do", `docs/server/01-index.md` §Security). The phone must **never** talk to a bare `tcp://0.0.0.0` listener. Transport options:

| Option                        | How                                                                                                                                        | Pros                                          | Cons                                                                   |
| ----------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------- | ---------------------------------------------------------------------- |
| **R1. Built-in SSH tunnel**   | App holds an SSH key (Keystore). It connects to the host and forwards to the server's **unix socket** (`direct-streamlocal@openssh.com`). It can also launch `crush server` over SSH if one isn't running. | Nothing exposed. Works with any SSH box. Uses existing auth. | Needs an SSH library (e.g. `sshj` or `mina-sshd`). Mobile reconnect is our job. |
| **R2. Private network**       | Tailscale / WireGuard. Server binds `tcp://<tailnet-ip>:port`.                                                                              | Simple client code                            | Network-level auth only. Any device on the tailnet gets full access.   |
| **R3. Auth reverse proxy**    | Caddy/nginx with TLS + bearer token or mTLS in front of a loopback `tcp://127.0.0.1` server.                                               | Works over the public internet                | Extra server setup. Proxy must not buffer SSE.                         |

Mobile-specific remote concerns:

- **Backgrounding / flaky network.** Run the remote server "by hand" (a systemd user unit or `tmux` + `crush server`) so workspaces survive drops, as in §4.1. An auto-started server would kill the run 10 s after the phone loses signal.
- **No SSE keepalives.** Mobile NATs drop idle TCP. We detect dead streams by pinging `GET /v1/health` periodically, then reconnect + refetch.
- **Notifications.** While the app is backgrounded, a foreground service holds the SSE stream and posts notifications for `permission_request`, `question_batch_request` and `run_complete`. No push server is needed.

## 6. UI (Compose, Material 3)

1. **Connections**: list of profiles (Local, SSH host, URL), with status dot and server version.
2. **Workspaces**: recent project paths per connection, plus "open path" with a remote directory picker over SSH (R1).
3. **Sessions**: list with title, cost and busy indicator. Create / rename / delete.
4. **Chat**:
   - Streaming assistant text (Markdown) and a collapsible reasoning block.
   - Tool-call cards: bash with live `tool_progress` output, file edits as a unified diff viewer, view/grep results.
   - Permission bottom sheet: Allow once / Allow for session / Deny, with `danger` highlighted.
   - Question sheet for all four question types. Secret sheet for pinentry/SSH prompts.
   - Composer: text, attach file/photo (base64 `attachments`), cancel button while busy, queued-prompt indicator.
5. **Settings**: model/provider picker (`/config/model`, `/config/provider-key`), permission mode (normal/yolo/sysadmin), LSP/MCP status, theme (can consume `host_theme`).

## 7. Phasing

| Phase | Scope                                                                                              |
| ----- | -------------------------------------------------------------------------------------------------- |
| 0     | Generate Kotlin API from `openapi.json`. SSE decoder. JVM tests against a real `crush server` on CI. |
| 1     | Remote via chosen transport. Connections → workspaces → sessions → chat with permissions and cancel. |
| 2     | Local mode: bundled binary, foreground service, unix socket, private project dir.                  |
| 3     | Questions, pinentry/SSH prompts, diffs, notifications, settings, LSP/MCP status.                   |
| 4     | Chosen on-device toolchain story (§4.2) and offline provider (§4.4).                               |

## 8. Decisions

| #  | Topic              | Decision                                   | Date       |
| -- | ------------------ | ------------------------------------------ | ---------- |
| D1 | Platform / UI      | Android only, Kotlin + Jetpack Compose     | 2026-12-03 |
| D2 | Modes              | Both local (on-device) and remote          | 2026-12-03 |
| D3 | On-device toolchain | **Termux integration** (option A, §4.2)   | 2026-12-03 |
| D4 | Remote transport   | **SSH tunnel** (R1, §5)                    | 2026-12-03 |
| D5 | Distribution       | **Personal sideload**                      | 2026-12-03 |

Implications:

- D3 + D5: because Crush runs inside Termux, bundling `libcrush.so` in the APK (§4.1) is likely unnecessary. How the app reaches a Termux-hosted server is still open (Q8).
- D5: the Play Store W^X and licensing constraints are mostly moot for personal use.

## 9. Open questions (need your decision)

1. **Offline meaning (still unanswered).** You said remote should work "even when the device has no internet". Remote needs *some* network path to the host (LAN, USB tether, VPN). Which do you mean?
   - (a) Remote over **LAN/Wi-Fi without internet**, and the host itself has internet for the LLM.
   - (b) **Fully offline** with a local LLM (on the phone or on a LAN host).
   - (c) Local mode is the offline one, and remote is the online one.
2. ~~On-device toolchain~~: decided (D3).
3. ~~Remote transport~~: decided (D4).
4. **Crush binary source for local mode**: build from upstream source in our Gradle/CI (pinned tag), or download the official `android/arm64` release artifact at build time?
5. ~~Distribution~~: decided (D5).
6. **Min SDK**: e.g. 26 (Android 8) or 29+?
7. **Upstream-coupling policy**: the client/server mode is marked **experimental**. Pin to a tested Crush version and check `/v1/version` at connect, or track `main`?
8. **How local mode connects to Crush in Termux.** Termux's socket lives in Termux's private storage, which another app can't open. Candidates:
   - (a) **SSH to Termux's `sshd` on `127.0.0.1:8022`**: reuses the remote SSH tunnel code, so local becomes just a "localhost" remote profile. Needs `pkg install openssh crush` in Termux.
   - (b) Crush in Termux on `tcp://127.0.0.1:port`: simple, but **any app on the phone** can control the agent (no auth).
   - (c) The app runs its own bundled `crush` (§4.1) and sends commands into Termux via `RUN_COMMAND`. More moving parts, and needs a Crush change or wrapper for the shell tool.

