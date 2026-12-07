# Notes for the author (not part of the PR)

## Where things are

- Fork branch: `ilgax/crush` branch `feat/tcp-auth-token`, head `7b0d6d10` (two commits).
- Based on `origin/main` (charmbracelet/crush) at `53032942` ("chore: auto-update files"), fetched 2026-12-07.
- Local clone: `scratchpad/crush-up`, worktree `scratchpad/wt/4-tcp-auth-token`, local branch `proposal/4-tcp-auth-token`.
- Patches: `0001` (feat) and `0002` (docs), generated with `git format-patch origin/main`.

## Opening the PR later

```
gh pr create --repo charmbracelet/crush --base main --head ilgax:feat/tcp-auth-token \
  --title "feat(server): optional bearer token authentication" --body-file PR.md
```

Rebase onto the current `origin/main` first, and re-run the checks listed in PR.md. The repo has no PR template or CONTRIBUTING file. AGENTS.md asks for semantic, mostly one-line commits, which the two commits follow. Drop the "Possible follow-ups" section if you prefer a shorter PR body.

## CLA

The CLA bot (`.github/workflows/cla.yml`) comments on the PR if you haven't signed. Reply on the PR with exactly:
`I have read the Contributor License Agreement (CLA) and hereby sign the CLA.`
Signatures are stored in `.github/cla-signatures.json`, keyed by GitHub login. The commit author email doesn't matter for this, the PR author's GitHub account does.

## Post in discussion #4107 first?

Yes, I'd comment first. A Charm admin said on 2026-11-04 that they are finishing client/server mode and preparing full docs, and this patch edits the same docs pages and the same client code. An unsolicited PR on top of that is the likeliest thing to be closed with "we're already doing this". A short comment costs nothing, shows the code exists, and lets them say yes or no. If there's no reply after a week or two, open the PR, since it is small.

Draft comment:

> Thanks for the update on client/server mode. For what it's worth, I had a small patch for the optional token auth requested in #4092: `CRUSH_SERVER_AUTH_TOKEN`, checked as `Authorization: Bearer` on everything except `/v1/health`, sent automatically by the Crush client, off by default. About 100 lines of code plus docs, no new dependencies. It's on my fork at ilgax/crush, branch `feat/tcp-auth-token`. I don't want to collide with what you're already building, so I'm happy to open a PR, rebase it onto your work, or drop it if auth is already planned. Let me know which you'd prefer.
