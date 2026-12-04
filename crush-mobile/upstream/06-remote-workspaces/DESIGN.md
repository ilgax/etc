# Remote workspaces

**Status:** Proposal / RFC. No code yet. Written against `main` @ `064780fb`.

## Summary

A remote workspace runs Crush, meaning the agent, config, API keys and the
sessions database, on the local machine, while the project lives on another
machine reached over SSH. The agent's tools read, edit and search files and
run commands on that machine. Today a workspace is a local directory: every
tool calls `os.*`, `exec.Command` or the mvdan/sh interpreter directly. This
proposal adds a small "host" seam between the tools and the operating system,
keeps the local implementation byte-for-byte equivalent to today's behavior,
and adds a remote implementation. We recommend that the remote implementation
talk to a small helper mode of the `crush` binary over an SSH stdio stream,
with an agentless SFTP mode as a possible fallback. The work splits into five
phases of reviewable PRs, the first of which changes no behavior.

## Motivation

- **Phone or tablet client.** Crush runs on the device (Termux, an iPad
  shell, or a mobile client talking to a local `crush server`) and works on a
  project on a dev box. The device has the keys and the history; the dev box
  has the toolchain.
- **Thin laptop, big remote.** Builds, tests and the language server run where
  the CPU and RAM are; the model conversation does not need to.
- **Keep secrets off shared machines.** Provider keys, OAuth tokens, MCP
  credentials and the session DB stay on a machine the user controls instead
  of a shared build host or a client's server.
- **One local Crush, many hosts.** The same config, skills, sessions list and
  `crush projects` view across every machine the user works on.

### Non-goals

- A remote IDE. No file browser, no remote editor, no port forwarding UI.
- Multi-host workspaces. One workspace is one host and one root path in v1.
- Windows remote hosts in v1. The remote side assumes POSIX paths, a POSIX
  shell and Unix process groups. Crush's local Windows support
  (`fsext/resolve_windows.go`, junction handling, `shell/exec_windows.go`) is
  a lot of surface to re-verify over a wire; it can come later.
- Syncing files between machines. Nothing is mirrored locally.
- Replacing `crush server`. Remote workspaces are opened *by* a local Crush
  (TUI or server); they do not change the client/server split.

## How this differs from what exists

| Option | Where keys/sessions live | Native tools, history, diffs | Needs |
| --- | --- | --- | --- |
| `crush server` on the remote, client connects over TCP | Remote | Yes | Keys on the remote; TCP exposure (see `docs/server/01-index.md` "No authentication" on `tcp://`) |
| SSH in and run `crush` in the remote terminal | Remote | Yes | Keys on the remote; a terminal session per use |
| PreToolUse hooks rewriting input (`updated_input`, `hooked_tool.go`) | Local | No: tools still touch the local FS | Per-tool shims; no remote file history |
| MCP stdio server over `ssh host <server>`, plus `options.disabled_tools` | Local | No: MCP tools replace built-ins, losing permissions-by-path, `filetracker`, `history`, LSP, diff rendering | An MCP filesystem server on the remote |
| sshfs / FUSE mount | Local | Yes for files; commands still run locally | FUSE (root on Android, often unavailable in containers); slow `grep`/`glob`; shell runs on the wrong machine |
| **This proposal** | Local | Yes | SSH access; for the helper backend, a `crush` binary on the remote |

## Where Crush assumes a local machine today

Every row below either calls the OS directly or spawns a local process.

| Component | File(s) | What it does locally | What remote needs |
| --- | --- | --- | --- |
| Path containment | `internal/fsext/resolve.go` (`ResolvePath`, `Root.Resolve/Scope/Rebase`), `internal/agent/tools/pathcheck.go` (`resolveTarget`, `askOutside`) | Walks components with `os.Lstat`/`os.Readlink` (the symlink fix in 3b9296cf) | Same walk against the remote FS, ideally executed remotely |
| No-follow create | `internal/fsext/create.go` (`CreateNoFollow`, `os.OpenRoot`) | Opens each parent through a directory handle | SFTP has no `openat`/`O_NOFOLLOW`; only a remote process can keep this guarantee |
| view | `tools/view.go` | `os.Stat`, `os.ReadDir` (did-you-mean), `os.Open` + scanner, `os.ReadFile` for images | `Stat`, `ReadDir`, ranged `Open` |
| edit / multiedit / write | `tools/edit.go`, `tools/multiedit.go`, `tools/write.go` (`writeFileWithParents` → `os.MkdirAll` + `os.WriteFile`) | Stat for mtime, read, write in place | `Stat`, `ReadFile`, `MkdirAll`, `WriteFile` (atomic) |
| ls | `tools/ls.go`, `fsext/ls.go` (`ListDirectory`, gitignore matcher) | Walks with gitignore rules | Remote walk, or server-side listing |
| glob | `tools/glob.go` (`runRipgrep`), `fsext/fileutil.go` (`GlobGitignoreAwareCtx`, doublestar) | `rg --files` via `getRgCmd`, fallback doublestar walk | Remote `rg`, remote fallback walk |
| grep | `tools/grep.go` (`searchWithRipgrep`, `searchFilesWithRegex`), `tools/rg.go`, `tools/grep_rg.go` | Local `rg --json`, fallback Go regex walk; results sorted by `os.Stat` mtime | Remote search; stat for ordering |
| download | `tools/download.go` | HTTP fetch on local machine, write via `fsext.CreateNoFollow` | Stream body to remote write |
| web_fetch | `tools/web_fetch.go` | Large pages go to `os.CreateTemp(workingDir, "page-*.md")` | Temp file must be readable by view/grep, so on the host |
| bash + jobs | `tools/bash.go`, `tools/background_jobs.go`, `tools/job_*.go`, `internal/shell/*` | mvdan/sh `interp.Runner` in-process; `processGroupExecHandler` (`exec_unix.go`) uses `interp.LookPathDir` and process groups; Turtle coreutils (`coreutils.go`); jq builtin; gpg/pinentry middleware (`gpg.go`); git hardening (`gitconfig.go`); askpass env (`run.go` → `sshaskpass.AskpassEnv`) | Commands run on the host; kill/stream/background over the wire |
| User `!` shell command | `backend/agent.go` (`shell.RunAndPersist`, `Cwd: ws.Path`), `workspace/app_workspace.go` | PTY run via `creack/pty` | Remote PTY |
| Custom (plugin) tools | `tools/custom.go` (`shell.Run`, `Cwd: c.workingDir`) | Runs user script with cwd = project | Decide: local with a local cwd, or remote |
| Hooks | `internal/hooks/runner.go` (`shell.Run`, `Cwd: r.cwd`), `input.go` (`CRUSH_PROJECT_DIR`, `CRUSH_CWD`) | Runs user commands with cwd = project | Run locally; cwd cannot be the remote path |
| File tracker | `internal/filetracker/service.go`, `db/sql/read_files.sql` | Stores relpath and `read_at = strftime('%s','now')`; `edit.go` compares file mtime against it | Remote mtime vs local clock: see clock skew |
| File history | `internal/history/file.go` | Stores path + content in SQLite | Unchanged; content comes via the host |
| Diffs | `internal/diff`, `internal/diffdetect` | Pure text | Unchanged |
| Permissions | `internal/permission/permission.go` (`Request` calls `os.Stat(opts.Path)` to pick a dir) | Local stat | Host stat, or callers pass the dir |
| LSP | `internal/lsp/client.go` (`createPowernapClient`, `readFile` via `os.OpenRoot`), `lsp/apply.go` (`os.Root`, `PlanEdit`), `lsp/manager.go` (`exec.LookPath`, `hasRootMarkers`) | powernap spawns the server with `exec.CommandContext` (`powernap@v0.1.7/pkg/lsp/client.go`, `startServerProcess`) | Server stdio over the wire; file reads and edits via host |
| System prompt | `internal/agent/prompt/prompt.go` (`loadContextFiles`, `processContextPath`, `isGitRepo`, `getGitStatus`, `runtime.GOOS`) | Reads AGENTS.md etc. with `os.ReadFile`/`WalkDir`; runs git via `shell.NewShell`; platform is the local OS | Read via host; git via host; platform of the host |
| Git branch | `internal/gitutil/branch.go` (`CurrentBranch` reads `.git/HEAD`), `server/git.go` | Local file read | Host read |
| Config discovery | `internal/config/load.go` (`lookupConfigs`, `lookupPlugins`, `ProjectBoundary` → `git rev-parse` via `exec.CommandContext`, `setDefaults` data dir = `<cwd>/.crush`), `config/init.go` (`ProjectNeedsInitialization`, `contextPathsExist`) | Project `crushrc` and `.crush/plugins/*.sh` run as Bash at load; data dir lives inside the project | Must not execute remote project code locally; data dir must be local |
| Skills | `internal/skills/skills.go` (`fastwalk`), `skills/trusted.go` (`TrustedRoots`), `config/load.go` (`ProjectSkillsDir`) | Walks skill roots on disk | Project skills via host; global skills stay local |
| Workspace identity | `backend/backend.go` (`CreateWorkspace`, `resolveWorkspaceKey` via `filepath.EvalSymlinks`, `dirid.Of`), `projects.Register` | One local path per workspace | Key = host identity + remote real path |
| Server API | `internal/proto/proto.go` (`Workspace.Path`), `server/endpoints.go` (`POST /v1/workspaces`) | `path` is local | A `remote` field |

Things that stay local and need no change: MCP clients (`tools/mcp`),
fetch/web_search/sourcegraph HTTP (they reach the internet from the local
machine, see open question 7), `crush_info`, `crush_logs`, `todos`,
`question`, job output spill files (`DataDirectory`), the DB, pub/sub, the UI.

`go.mod` today: `golang.org/x/crypto` is an indirect dependency only (no
direct imports of `x/crypto/ssh`); there is no SFTP library. Crush does not
watch files (`fsnotify` is indirect only); staleness is detected by comparing
mtimes at edit time.

## Proposed design

### 1. The host seam

A new package, `internal/host`, holds implementations. Consumers declare the
small interfaces they need, per AGENTS.md ("define interfaces in consuming
packages"). The union looks roughly like this (sketch, not final):

```go
// Declared in consumers, e.g. internal/agent/tools.
type fileSystem interface {
    Stat(ctx context.Context, path string) (fs.FileInfo, error)
    Lstat(ctx context.Context, path string) (fs.FileInfo, error)
    Readlink(ctx context.Context, path string) (string, error)
    ReadFile(ctx context.Context, path string, max int64) ([]byte, error)
    Open(ctx context.Context, path string) (io.ReadCloser, error)
    ReadDir(ctx context.Context, path string) ([]fs.DirEntry, error)
    WriteFileAtomic(ctx context.Context, path string, data []byte, perm fs.FileMode) error
    CreateNoFollow(ctx context.Context, physical string, perm fs.FileMode) (io.WriteCloser, error)
    MkdirAll(ctx context.Context, path string, perm fs.FileMode) error
    Resolve(ctx context.Context, root, path string) (physical string, inside bool, err error)
}

type searcher interface {
    Grep(ctx context.Context, req GrepRequest) ([]GrepMatch, bool, error)
    Glob(ctx context.Context, req GlobRequest) ([]string, bool, error)
    List(ctx context.Context, req ListRequest) ([]string, bool, error)
}

type executor interface {
    // Start runs a shell command with the Crush shell stack on the host.
    Start(ctx context.Context, req ExecRequest) (Process, error)
}

type Process interface {
    Stdout() io.Reader
    Stderr() io.Reader
    Signal(sig syscall.Signal) error // process group
    Wait() (exitCode int, err error)
    Resize(cols, rows int) error     // PTY only
}
```

Notes:

- `context.Context` is first everywhere; the local implementation ignores it
  for fast calls. Remote calls need cancellation.
- `Resolve` and `searcher` are deliberately *operations*, not built from
  `Lstat`/`ReadDir` loops: over a network each loop iteration is a round trip.
  Locally they call today's `fsext.ResolvePath`, `fsext.ListDirectory`,
  `searchWithRipgrep`, etc.
- Paths on the host are always absolute, slash-separated host paths. Crush
  uses the remote path as-is (no local mirror path), so tool output, history,
  permission prompts and LSP URIs all name the real remote path and no
  path mapping is needed. Code that handles host paths must use `path`, not
  `path/filepath`, once the client may be Windows (open question 9).
- `host.Local` wraps exactly today's calls. `host.Remote` is a client for the
  wire protocol below.

### 2. Transport and remote backend

Two layers: a **transport** that yields one `io.ReadWriteCloser` to the
remote, and a **backend** protocol on top.

**Transport.** Default: spawn the system `ssh -T [opts] host -- <command>`
and use its stdio. This gets `~/.ssh/config`, `ProxyJump`, ssh-agent,
FIDO/security keys, certificates and `known_hosts` for free, and credential
prompts already flow through Crush's integrated askpass
(`internal/sshaskpass`, `AskpassEnv`, rendered by `internal/ui/model/ssh.go`
and `POST /v1/workspaces/{id}/ssh/answer`). Because everything is multiplexed
inside one stream, no ControlMaster is needed. A pure-Go transport
(`x/crypto/ssh` + `x/crypto/ssh/knownhosts` + `x/crypto/ssh/agent`) can be
added later for clients without an `ssh` binary (iOS, some Windows setups);
it would have to reimplement ssh_config parsing, ProxyJump and FIDO support,
so it should not be the first one.

**Backend A (recommended): `crush` helper over stdio.** A hidden subcommand,
for example `crush host serve --stdio --root /abs/path`, runs on the remote
and serves the host interfaces with `host.Local`. The remote side therefore
runs the *same* code as a local workspace: `fsext.ResolvePath`,
`CreateNoFollow`, `os.Root`-based LSP edits, `rg` with the Go fallback, the
mvdan/sh stack with block list, Turtle coreutils, jq, git hardening and
process-group kill. The protocol can be length-prefixed JSON or reuse the
JSON-RPC library already in `go.mod` (`github.com/sourcegraph/jsonrpc2`):
one request id per call, streamed frames for exec output and large reads.

**Backend B (agentless): SFTP + exec.** `github.com/pkg/sftp` (new
dependency) over an `ssh -s sftp` stdio stream for files, plus separate
`ssh host -- sh -c ...` processes (or `x/crypto/ssh` channels) for commands.
Works on any host with sshd and no install step, but see the comparison.

| | Helper (A) | SFTP (B) |
| --- | --- | --- |
| Install on remote | `crush` binary (static, `CGO_ENABLED=0`; same build for linux/{amd64,arm64}) | None |
| Version skew | Must negotiate a protocol version | SFTP v3 is stable |
| Symlink-safe writes (3b9296cf, `CreateNoFollow`) | Kept: runs remotely | Not possible: SFTP v3 has no `openat`/no-follow open; resolve-then-write is racy |
| Containment check | One call, remote `ResolvePath` | One `Lstat`/`Readlink` round trip per component, or `realpath`, which fails on missing paths |
| grep/glob | Remote `rg` or remote Go fallback; one call | Remote `rg` via exec if present; else a walk over SFTP (very slow) |
| Shell semantics | Identical to local (same interpreter, coreutils, block list) | Remote `sh -c`: no Turtle, no jq builtin, block list only checked locally on the AST |
| Background jobs, kill | Process groups, as local | Needs a wrapper that reports the PGID; RFC 4254 `signal` requests are not reliably honored by sshd |
| LSP | Proxy stdio of a remote process | Exec channel stdio |
| Atomic writes | `fsext.AtomicWriteFile` remotely | temp + `posix-rename@openssh.com` if the server supports it |

We recommend shipping A first and treating B as optional (open question 1).
The cost of A is the install step. Options, from least to most magic: the
user installs Crush on the remote; Crush checks `crush --version` over SSH
and offers to copy *its own binary* when the remote `uname -sm` matches the
local build; never download from the internet on the user's behalf without
asking. The helper is cached under `~/.cache/crush/host/<version>/` on the
remote.

**Connection management.** One transport per workspace. Keepalive is a
protocol-level ping (plus `ServerAliveInterval` when we pass ssh options).
On EOF the client reconnects with backoff, re-runs the version handshake,
and surfaces state through the existing `workspace.ConnectionEvent`
(`ConnectionDegraded`/`ConnectionRecovered`) so the TUI already knows how to
show it. In-flight calls fail with a typed `ErrHostDisconnected`; see failure
modes.

### 3. Shell tool

The bash tool already builds fresh `shell.Options` per call (`bash.go`,
`executeBashCommand` → `GetBackgroundShellManager().Start`), so there is no
cross-call env or cwd to keep; the tool reports `<cwd>` per call. That makes
the choice simpler.

- **(a) Send the command string to the remote.** With the helper, the
  helper runs `shell.Run`/`RunAndCapturePTY` remotely with the same
  `RunOptions`. Without the helper, `sh -c` on the remote.
- **(b) Keep the interpreter local and route exec/files through the host**
  using `interp.ExecHandler`, `OpenHandler`, `StatHandler`,
  `ReadDirHandler2`. This does not work well: `interp.Dir` calls `os.Stat`
  locally (`mvdan.cc/sh/v3@v3.15.0/interp/api.go`), `LookPathDir` stats
  locally (`handler.go`), Turtle coreutils operate on the local filesystem,
  every pipeline stage becomes a separate remote process, and data in
  `a | b` would cross the network twice.

**Recommendation: (a).** Locally, Crush still parses the command for the
permission prompt and the block list (`shell.CheckCommand`, `blockFuncs`,
`safe.go`) exactly as today. `UntrustedGitConfig`, which runs git to inspect
config, becomes a host call. Background jobs live in the helper; the local
`BackgroundShellManager` keeps a proxy entry per job so `job_output`,
`job_kill` and `job_list` are unchanged. Askpass and pinentry: a command on
the remote that triggers `ssh` or `gpg` needs a prompt; the helper starts its
own askpass socket remotely (same `sshaskpass` code) and forwards
`PromptRequest`s over the protocol to the local UI. This can be Phase 2b;
until then the helper sets `SSH_ASKPASS_REQUIRE=never` and `GIT_TERMINAL_PROMPT=0`
so commands fail fast instead of hanging.

Environment: the helper inherits sshd's non-login environment, which often
lacks the user's `PATH` additions. Start it as `$SHELL -lc 'exec crush host
serve …'` by default (open question 5). Local env (including `ws.Env` from the
client) is *not* forwarded; it may contain secrets.

### 4. grep, glob and ls

These become `searcher` calls executed entirely on the host, returning the
same structures (`grepMatch` sorted by mtime, truncation flags). With the
helper this is today's code running remotely, including the `rg` → Go
fallback. In SFTP mode, use remote `rg`/`find` via exec when present and
refuse the slow walk above a file-count limit rather than silently taking
minutes. No cross-call caching in v1: results must reflect edits the shell
just made, and invalidation without a watcher is error-prone.

### 5. File tracker, history, diffs

- Content is read and written through the host; `history.Service` and
  `internal/diff` are unchanged and store remote absolute paths in the local
  DB. The DB is per workspace (below), so paths cannot collide with local ones.
- **Clock skew.** `read_files.read_at` is the local clock
  (`strftime('%s','now')`), and `edit.go`/`write.go` reject an edit when the
  file's mtime is after it. With a remote file, a remote clock ahead of the
  local one produces false "modified since read" errors; behind it hides real
  modifications. Fix: record the file's own `(mtime, size)` as observed at
  read time and compare against a fresh stat. That is a small migration on
  `read_files` and also fixes the same issue on network filesystems locally.

### 6. Permissions and containment

- Containment is judged on the host, against the host's real root:
  `Resolve(root, path)` returns the physical path and `inside`. The
  `fsext.Root` value gains a host-aware constructor; `resolveTarget`,
  `Root.Scope` and the grant-scoping logic stay as they are.
- `permission.Service.Request` stops calling `os.Stat` itself; callers pass
  whether the path is a directory (they all stat it already).
- Prompts, grants and modes are unchanged and local. The prompt and the TUI
  show the host (e.g. `devbox:/srv/app/main.go`) so a grant is never
  mistaken for a local path.
- Writes use the helper's `CreateNoFollow`/`AtomicWriteFile`, keeping the
  3b9296cf guarantee that a write lands where the user approved.
- **Host keys.** With the system `ssh` transport, `known_hosts` and
  `StrictHostKeyChecking` are ssh's job; first-contact confirmations go
  through askpass (`KindConfirm`). With `x/crypto/ssh`, use
  `knownhosts.New` on the user's files and never `InsecureIgnoreHostKey`.
- **Auth.** ssh-agent and keys via the system client. Agent *forwarding* to
  the remote is off by default; the agent's commands could otherwise use the
  user's keys on other hosts.

### 7. LSP

powernap v0.1.7 spawns the server itself (`NewClient` →
`startServerProcess` → `exec.CommandContext`), but its transport already
works on an `io.ReadWriteCloser` (`transport.NewConnection`). A small
upstream powernap change, letting `ClientConfig` supply that stream, lets
`lsp.Client` run the server as a host process. Because Crush uses real
remote paths, `rootURI` and document URIs need no mapping. `Client.readFile`
(`os.OpenRoot`), `lsp/apply.go` (`PlanEdit`, `os.Root`) and
`manager.go` (`lookPath`, `hasRootMarkers`) go through the host; with the
helper, `PlanEdit`/`Apply` can run remotely unchanged. **v1 disables LSP for
remote workspaces**; Phase 3 adds it.

### 8. Project files: context, skills, config, plugins, hooks

| Item | v1 behavior | Why |
| --- | --- | --- |
| Context files (AGENTS.md, CRUSH.md, … from `defaultContextPaths`) | Read from the host | Data, not code |
| Global context files, global skills, global config | Local | User's own |
| Project skills (`.agents/skills`, `.crush/skills`, …) | Discovered and read on the host, `TrustedRoots` evaluated on the host | Instructions only; any scripts they mention run on the host via bash |
| Project `crushrc`, `crush.json`, `.crush/plugins/*.sh` | **Not loaded** | `crushrc` and plugins execute as Bash at config load, and `crush.json` can declare hooks, MCP stdio commands, LSP commands and custom tools, all of which run *locally*. A remote repo must not get code execution on the user's laptop. |
| Hooks | Global hooks run locally with `Cwd` = the workspace's local data dir; env gains `CRUSH_REMOTE_HOST`; `CRUSH_PROJECT_DIR` is the remote path | Hook payloads carry remote paths; hooks that read files must know that |
| Custom (plugin) tools | Global ones run locally with a local cwd | Same reasoning |
| Platform and git status in the prompt | From the host (`uname`, git via host exec, hardened as today) | The model must target the remote OS |

A per-remote local overlay config (for example a `crushrc` in the
workspace's local data dir) gives users a place for project-specific LSP or
permission settings without trusting the repo (open question 3).

### 9. Opening one

Proposed, none of this exists yet:

- CLI: `crush --remote devbox:/srv/app` (ssh destination syntax, host may be
  an `~/.ssh/config` alias), or `crush -c ssh://user@host:2222/srv/app`.
- Server API: `POST /v1/workspaces` gains an optional object
  `"remote": {"destination": "devbox", "path": "/srv/app", "backend": "helper"}`.
  `path` keeps meaning a local path; a request with `remote` must not also set
  it. `proto.Workspace` echoes `remote` and a connection state.
  `CreateWorkspace` dedupes on the remote key instead of
  `resolveWorkspaceKey`/`dirid.Of`. Clients that do not know the field keep
  working.
- Named remotes in global config so mobile clients can offer a picker
  (shape is open question 4).
- TUI: host shown next to the path in the header and in permission dialogs;
  the existing connection-degraded notice covers host disconnects.

### 10. Data directory

Never inside the project. Default:
`$XDG_DATA_HOME/crush/remotes/<host-key>/<sha256(real remote root)[:16]>/`,
where `<host-key>` is the host key fingerprint once known (so an alias change
does not orphan sessions) with the destination string as a readable label.
`projects.Register` records it so `crush projects` and `crush stats --all`
see remote projects. `--data-dir` still overrides.

### 11. Failure modes

- **Disconnect mid-call.** Read-only calls are retried once after reconnect.
  Writes and exec are not retried; the tool returns an error naming the host
  and that the outcome is unknown. Running processes die with the helper
  unless started as background jobs, which the helper can keep alive across
  a reconnect for a grace period (open question 6).
- **Timeouts.** Per-call deadlines from the tool's context; a stuck host
  makes calls fail, not the TUI hang.
- **Partial writes.** All tool writes become temp + rename on the host
  (today `writeFileWithParents` writes in place with `os.WriteFile`; making
  that atomic locally too is a separate, small PR).
- **Large and binary files.** Size checks happen on the host before transfer
  (view's `MaxViewSize`-style limits apply to bytes on the wire). Image reads
  in view are capped the same way.
- **Encoding and line endings.** Bytes are transferred verbatim;
  `ToUnixLineEndings`/`ToWindowsLineEndings` logic stays in the tools.
- **Helper version mismatch.** Handshake refuses with a clear message and the
  install/upgrade offer.

## Security considerations

1. Remote project config, plugins, hooks and custom tools never execute
   locally. Only data (context files, skills text) crosses from remote to
   local.
2. Containment and symlink checks run on the host against its real
   filesystem; writes keep no-follow semantics (helper backend).
3. Host keys are verified by ssh or `knownhosts`; no trust-on-first-use
   without a prompt.
4. No agent forwarding and no local environment forwarding by default.
5. API keys, OAuth tokens and the DB never leave the local machine. The
   remote sees file contents and commands, as it would with a human.
6. Permission prompts name the host. Grants are scoped to the workspace,
   which is keyed by host.
7. Auto-installing the helper copies only the running binary, after asking.
8. The block list remains a guardrail, not a sandbox, on either side
   (`run.go`, `standardHandlers` comment).

## Phased plan

**Phase 0: seams, no behavior change.**
Introduce `internal/host` with `Local` only. Thread it through
`tools/view.go`, `edit.go`, `multiedit.go`, `write.go`, `ls.go`, `glob.go`,
`grep.go`, `download.go`, `web_fetch.go`, `bash.go`, `custom.go`,
`internal/permission` (drop the `os.Stat`), `internal/filetracker`,
`internal/agent/prompt`, `internal/gitutil`, `internal/shell` (base exec
handler injectable), and the constructor calls in `agent/coordinator.go`
(`tools.New*`). Split across several PRs by tool group.
Risk: low but wide. Tests: existing suites unchanged, plus
`containment_test.go` run against `host.Local` through the interface.

**Phase 1: read-only remote.**
Helper subcommand, protocol, ssh-stdio transport, `host.Remote` for
`Stat/ReadFile/ReadDir/Resolve` and `searcher`; view, ls, glob, grep, context
files and project skills remote; writes and bash disabled for remote
workspaces; project config ignored; local data dir. Risk: medium (new
protocol). Tests: run the helper in-process over `net.Pipe` (no SSH) and
re-run the tool suites against it; one integration test against a real
`sshd` behind a build tag in CI.

**Phase 2: writes and shell.**
edit/multiedit/write/download/web_fetch via host; file tracker migration for
`(mtime, size)`; bash, jobs and the user `!` command via the helper with PTY;
askpass/pinentry forwarding as 2b. Risk: high. Tests: containment suite
against the helper, kill/background/job tests from `internal/shell` run
remotely, disconnect injection on the pipe.

**Phase 3: LSP.** powernap stream option; host-backed `readFile`,
`PlanEdit/Apply`, root markers. Tests: `internal/lsp/lsptest` fake server run
as a host process.

**Phase 4: server API and clients.** `remote` on `POST /v1/workspaces`,
proto/OpenAPI updates, `docs/server`, TUI header, named remotes. Tests:
`internal/server` e2e tests with an in-process helper.

Optional later: SFTP agentless backend; pure-Go SSH transport.

## Alternatives considered

- **Hooks only.** `updated_input` can rewrite a tool call but the tool still
  executes locally; there is no hook point for reads, history or diffs.
- **MCP-based remote tools.** Works today, but replaces built-ins wholesale:
  no path permissions, no file history, no stale-read check, no LSP, and
  diff rendering depends on the MCP server.
- **FUSE/sshfs.** Unavailable without root on Android and in many containers;
  commands still run locally against a slow mount.
- **Remote `crush server`.** Already works, but puts keys and sessions on the
  remote, which is what this proposal avoids.
- **SFTP only, no helper.** Simpler to deploy; loses no-follow writes and
  pays a round trip per path component and directory entry. Kept as an
  optional fallback.
- **Helper only, no seam (remote crush does everything).** That is the remote
  `crush server` again. The helper here holds no keys, no config and no DB:
  it is a filesystem/exec server rooted at one directory.

## Open questions for maintainers

1. Is shipping a `crush host serve` helper acceptable, or must v1 be
   agentless (SFTP)? Is auto-copying the local binary acceptable when
   OS/arch match?
2. Where should the host interfaces live: per-consumer interfaces with
   `internal/host` holding implementations, or one shared interface?
3. Should a remote project's `crush.json`/`crushrc` ever be honored, for
   example behind an explicit per-host+path trust prompt, or only a local
   overlay?
4. Config shape for named remotes: a crushrc builtin, a JSON block, or only
   CLI/API?
5. Login shell (`$SHELL -lc`) or plain exec for the helper?
6. Should background jobs survive a reconnect, and for how long?
7. Should fetch/download run from the remote so intranet URLs reachable only
   from the dev box work? Today they run locally.
8. Is the `read_files` `(mtime, size)` migration welcome as a standalone fix?
9. Do we support Windows *clients* for remote workspaces in v1? Host paths
   would need `path` rather than `filepath` throughout the touched code.
10. Is an upstream powernap change to accept an existing stream acceptable,
    or should LSP be proxied through the helper with powernap spawning the
    `ssh`/helper command?
11. Which RPC framing: reuse `github.com/sourcegraph/jsonrpc2` (already
    a direct dependency) or a minimal length-prefixed JSON protocol?
