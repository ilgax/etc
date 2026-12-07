# Remote workspaces: local Crush, project on another machine over SSH

A design for running Crush (agent, config, API keys, sessions) on the local machine while the project lives on another machine over SSH, with the built-in tools reading, editing, searching and running commands there.

Use cases: a phone or tablet working on a dev box, a thin laptop using a big remote for builds and LSP, keeping provider keys and sessions off shared machines, and one Crush setup across many hosts. Running `crush server` on the remote already works, but puts keys and sessions there.

Outline:

- A small `internal/host` seam between the tools and the OS. The local implementation behaves exactly as today.
- A remote implementation talking to a helper mode of the `crush` binary over an SSH stdio stream. The helper holds no keys, config or database; it serves files and processes rooted at one directory. SFTP is an optional agentless fallback.
- Phased, reviewable PRs: 0) the seam, no behavior change; 1) read-only remote; 2) writes and shell; 3) LSP; 4) server API and clients.
- Permissions, path containment, file history and diffs keep working because the built-in tools stay in charge (unlike MCP-based remote tools).

Full design, including failure modes, security and alternatives: <!-- link to DESIGN.md, e.g. a gist or the fork -->

Main questions:

1. Is this in scope for Crush at all?
2. Is a `crush host serve` helper acceptable, or must v1 be agentless (SFTP)?
3. Should a remote project's `crush.json` ever be honored, or only a local overlay?
4. Would Phase 0 (the seam alone, no behavior change) be accepted on its own?

No code yet; Phase 0 would come first if the direction is welcome.
