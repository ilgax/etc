# fix(view): reject images that fail to decode

- [x] I have read [`CONTRIBUTING.md`](https://github.com/charmbracelet/.github/blob/main/CONTRIBUTING.md).
- [ ] I have created a discussion that was approved by a maintainer (for new features). Not needed: this is a bug fix.

The `view` tool only sniffs the first bytes of an image file, so a corrupt image is attached as is. It then sits in the session history and the provider rejects every later request in that session. This decodes the image first and returns a text error instead, so the agent can fix the file.

Fixes #<issue> (to be opened first, see NOTES.md).

## Steps to reproduce

```
printf '\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x00\x00\x00\x00' > bad.png
```

With a vision model, ask the agent to view `bad.png`, then send any other prompt. Before, the image is attached and the provider answers with e.g. `could not parse image: ... CRC error ... IHDR`, on that prompt and every later one. After, `view` answers `Image file is not a valid png: ...` and the session keeps working.

## What changed

- `internal/agent/tools/view.go`: new `validateImage` fully decodes the bytes with `image/png`, `image/jpeg`, `image/gif` or `golang.org/x/image/webp` (already a direct dependency) for the sniffed type. `view` calls it before `NewImageResponse` and returns `Image file is not a valid <type>: <err>` on failure. A full decode is used because `DecodeConfig` only reads the header and misses bad chunk CRCs.
- Images are capped at `MaxViewSize` (200KB), so the decode cost is small.

This keeps new corrupt images out of the history. It does not repair a session that already holds one; the issue describes the manual workaround.

## Testing

```
go test ./internal/agent/tools/...   ok
go vet ./internal/agent/tools/       ok
```

New `TestViewToolImageValidation` in `internal/agent/tools/view_test.go`: a valid PNG and JPEG are returned as images; a PNG with a flipped IHDR CRC byte and a truncated JPEG return an error and no image data.
