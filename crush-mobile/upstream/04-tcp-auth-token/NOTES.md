# Notes for the author (not part of the PR)

## Where things are

- Fork branch: `ilgax/crush` branch `feat/tcp-auth-token`, head `752a8185` (two commits).
- Based on `origin/main` (charmbracelet/crush) at `2c6613af` ("fix(agent): use session model for Assisted-by trailer and crush_info (#4586)"), fetched 2026-12-09; rebased after the docs moved to `docs/server/03-configuration.md` and `docs/server/api/index.md` (#4535).
- Local clone: `scratchpad/crush-up`, worktree `scratchpad/wt/4-tcp-auth-token`, local branch `proposal/4-tcp-auth-token`.
- Patches: `0001` (feat) and `0002` (docs), generated with `git format-patch origin/main`.

## Opening the PR later

```
gh pr create --repo charmbracelet/crush --base main --head ilgax:feat/tcp-auth-token \
  --title "feat(server): optional bearer token authentication" --body-file PR.md
```

Rebase onto the current `origin/main` first, and re-run the checks listed in PR.md. Charm's PR template and CONTRIBUTING.md live in the org-wide `charmbracelet/.github` repo (not in crush), and PR.md starts with its two checkboxes. AGENTS.md asks for semantic, mostly one-line commits, which the two commits follow. Drop the "Possible follow-ups" section if you prefer a shorter PR body.

## CLA

The CLA bot (`.github/workflows/cla.yml`) comments on the PR if you haven't signed. Reply on the PR with exactly:
`I have read the Contributor License Agreement (CLA) and hereby sign the CLA.`
Signatures are stored in `.github/cla-signatures.json`, keyed by GitHub login. The commit author email doesn't matter for this, the PR author's GitHub account does.

## Post in discussion #4107 first: required

Charm's CONTRIBUTING.md (https://github.com/charmbracelet/.github/blob/main/CONTRIBUTING.md) says new features need a Discussion first, and the PR template asks: "I have created a discussion that was approved by a maintainer (for new features)." #4107 exists, but no maintainer has approved token auth, so do not open the PR until one does. Then tick the box and link the approval.

Status as of 2026-12-07:
- The last reply in #4107 is from 2026-11-04 (Charm Admin): "We are finishing the client/server mode at the moment, as well as preparing a full documentation." Nothing since.
- That documentation has since landed on main: "docs: add the client / server mode specs" (#4322, 2026-11-26) and "docs: add more pages and fix existing" (#4530, 2026-12-03). `docs/server/01-index.md` now marks `tcp://` as "No authentication; read Security", and its Security section says to bind TCP to `127.0.0.1` only. So the promised docs shipped without auth, and the current documented stance is "TCP is unauthenticated, keep it on loopback".
- CONTRIBUTING.md also requires agreeing that you authored the content or have the rights to it under MIT.

Draft comment for #4107:

> Following up now that your client/server docs have landed (#4322, #4530). The Security section says TCP has no authentication and should stay on `127.0.0.1`, which leaves no safe option for clients on another machine or another app on the same device. Would you accept an opt-in token for this? I have a small patch ready: `CRUSH_SERVER_AUTH_TOKEN`, checked as `Authorization: Bearer` on every request except `GET /v1/health`, sent automatically by the Crush client, off by default. About 100 lines of code plus tests and docs, no new dependencies, on my fork at ilgax/crush, branch `feat/tcp-auth-token`. If you'd prefer a different design (a token file, a flag, or none at all), I'm happy to change it or drop it.
