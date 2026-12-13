# Notes for the author (not part of the issue)

- Seen on 2026-12-14 in the mobile app with Crush v1.0.0 in Termux: Hyper with DeepSeek V4.1 Flash, then Luna (screenshots in the session).
- `main` at a5130690 (2026-12-09) still has the same `view.go` code: only `sniffImageMimeType`, no decode.
- Searched issues for "Invalid image attachment", "CRC" with image, "corrupt image view": nothing matching.
- Not verified: that the repro file in step 2 triggers the exact provider error. Try it once before posting.
- Open with:
  `gh issue create --repo charmbracelet/crush --title "A corrupt image read by view breaks the session for good" --body-file ISSUE.md`
