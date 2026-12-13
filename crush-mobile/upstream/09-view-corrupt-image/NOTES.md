# Notes for the author (not part of the issue)

- Seen on 2026-12-14 in the mobile app with Crush v1.0.0 in Termux: Hyper with DeepSeek V4.1 Flash, then Luna (screenshots in the session).
- `main` at a5130690 (2026-12-09) still has the same `view.go` code: only `sniffImageMimeType`, no decode.
- Searched issues for "Invalid image attachment", "CRC" with image, "corrupt image view": nothing matching.
- Not verified: that the repro file in step 2 triggers the exact provider error. Try it once before posting.
- Open with:
  `gh issue create --repo charmbracelet/crush --title "A corrupt image read by view breaks the session for good" --body-file ISSUE.md`

## Fix branch (added 2026-12-13)

- Fork branch: `ilgax/crush` branch `fix/view-invalid-image`, head `e5fcc172` (one commit: `fix(view): reject images that fail to decode`).
- Based on `origin/main` (charmbracelet/crush) at `46995314`, fetched 2026-12-13.
- Local clone: `scratchpad/crush-up`, worktree `/tmp/claude-0/-home-user-etc/7f2bc0d9-e143-5c01-a665-3faa09023c7a/scratchpad/wt/9-view-corrupt-image`.
- Patch: `0001-fix-view-reject-images-that-fail-to-decode.patch`. PR text: `PR.md` (replace `#<issue>` once the issue is open).
- Amended 2026-12-13 after review: `DecodeConfig` + 8000 px/side limit before the full decode (decompression bomb), animated WebP gets header check only.
- Not run: `golangci-lint` (installed binary is built with Go 1.25, repo needs 1.27.4) and `gofumpt` (not installed); `gofmt -l` is clean.

Open the issue first (command above), then:

```
gh pr create --repo charmbracelet/crush --base main --head ilgax:fix/view-invalid-image \
  --title "fix(view): reject images that fail to decode" --body-file PR.md
```
