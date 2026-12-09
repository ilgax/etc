# Notes for the author (not part of the PR)

## Where things are

- Fork branch: `ilgax/crush` branch `fix/run-complete-ordering`, head `0beba906` (one commit).
- Based on `origin/main` (charmbracelet/crush) at `2c6613af` ("fix(agent): use session model for Assisted-by trailer and crush_info (#4586)"), fetched 2026-12-09.
- Local clone: `scratchpad/crush-up`, worktree `scratchpad/wt/3-run-complete-ordering`, local branch `proposal/3-run-complete-ordering`.
- Patch: `0001`, generated with `git format-patch origin/main`.

## Opening the PR later

```
gh pr create --repo charmbracelet/crush --base main --head ilgax:fix/run-complete-ordering \
  --title "fix(app): deliver run_complete after the reply's message events" --body-file PR.md
```

Rebase onto the current `origin/main` first and re-run the checks listed in PR.md. Bug fixes need no discussion (CONTRIBUTING.md), which is why the second template box stays unticked with a note.

## CLA

If the CLA bot comments, reply on the PR with exactly:
`I have read the Contributor License Agreement (CLA) and hereby sign the CLA.`

## Related issues

None for this bug (searched issues and PRs for run_complete, RunComplete, run-complete, ordering). Related but different: #3036 (closed, drain message events after done in `RunNonInteractive`), #3278 (open, subscriber-before-publisher race on startup).

## Reproduction

Only the scripted test reproduces it (94 to 100 failures in 100 runs without the fix). I did not reproduce it against a real model, where the window is small.
