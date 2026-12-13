# fix(view): reject images that fail to decode

- [x] I have read [`CONTRIBUTING.md`](https://github.com/charmbracelet/.github/blob/main/CONTRIBUTING.md).
- [ ] I have created a discussion that was approved by a maintainer (for new features). Not needed: this is a bug fix.

The `view` tool only sniffs the first bytes of an image file, so a corrupt image is attached as is. It then sits in the session history and the provider rejects every later request in that session. This checks the image's size from its header, then decodes it, and returns a text error instead, so the agent can fix the file.

Fixes #4641.

## Steps to reproduce

```
printf '\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x00\x00\x00\x00' > bad.png
```

With a vision model, ask the agent to view `bad.png`, then send any other prompt. Before, the image is attached and the provider answers with e.g. `could not parse image: ... CRC error ... IHDR`, on that prompt and every later one. After, `view` answers `Image file is not a valid png: png: invalid format: invalid checksum` and the session keeps working.

## What changed

- `internal/agent/tools/view.go`: new `validateImage` checks the image for the sniffed type (`image/png`, `image/jpeg`, `image/gif` or `golang.org/x/image/webp`, already a direct dependency). `view` calls it before `NewImageResponse` and returns `Image file is not a valid <type>: <err>` on failure.
- It reads the header with `DecodeConfig` first. A header declaring more than 8000 pixels per side (`MaxViewImageSide`) gets `Image is too large (WxH). Maximum is 8000 pixels per side`. This is because a full decode allocates by the declared size before reading pixels: a 142-byte PNG declaring 60000x60000 made Go allocate 3.4 GB.
- Only then does it fully decode. `DecodeConfig` alone is not enough: it stops after the header, so damage further in (for example a bad CRC in a later chunk) goes unnoticed.
- GIF: `gif.DecodeAll` rejects frames outside the logical screen, so the limit on the screen size also bounds every frame.
- Animated WebP: `x/image/webp` cannot decode animations, so these get the header and size check only and are not fully decoded. Still WebPs are fully decoded.
- Images are capped at `MaxViewSize` (200KB) as before.

This keeps new corrupt images out of the history. It does not repair a session that already holds one; the issue describes the manual workaround.

## Testing

```
go test ./internal/agent/tools/...   ok
go vet ./internal/agent/tools/       ok
```

`TestViewToolImageValidation` in `internal/agent/tools/view_test.go`:

- Accepted: valid PNG, JPEG, GIF, still WebP and a minimal animated WebP.
- Rejected as invalid: a PNG with a flipped IHDR CRC byte, a truncated JPEG and a truncated still WebP.
- Rejected as too large from the header alone: PNG headers declaring 60000x60000 and 8001x1. An 8000x1 header passes the size check.
