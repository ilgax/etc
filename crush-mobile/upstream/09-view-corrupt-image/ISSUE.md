# A corrupt image read by `view` breaks the session for good

## What happens

The `view` tool attaches an image file's bytes after only sniffing the first bytes for the MIME type (`internal/agent/tools/view.go`, `sniffImageMimeType`). The image is never decoded, so a file that starts with the PNG signature but is otherwise broken is accepted and stored in the session history.

The provider then rejects the request, and because the image is in the history, every later prompt in that session fails the same way, whatever is typed:

```
stream error: input_image image_url could not parse image: Format error decoding Png:
CRC error: expected 0x89509693 have 0x22c48a4e while decoding ChunkType { type: IHDR, ... } chunk.
```

Another provider answered the same session with `Bad Request: Invalid image attachment format. Please make sure the image is valid and has a supported format.`

Switching to another vision model fails the same way. Switching the session to a model without vision works (`preparePrompt` drops the image), but summarizing there does not always clear it: when the image is inside the recent tail that compaction keeps verbatim (`compaction.tail_tokens`, at least 4096 tokens), it is still sent after switching back to a vision model.

## Steps to reproduce

1. Use a model with vision.
2. Create a PNG with a valid signature and a broken chunk, e.g.
   `printf '\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x00\x00\x00\x00' > bad.png`
3. Ask the agent to view `bad.png`.
4. Send any further prompt in the same session.

In my case the agent had written the PNG itself with a Bash step that converted a raw screen capture.

## Expected

`view` returns an error the agent can act on (for example "bad.png is not a valid PNG: ...") instead of the image, so the session keeps working and the agent can fix the file.

## Possible fix

In `view.go`, decode the image (or at least `image.DecodeConfig`, with the format decoders already registered) before `NewImageResponse`, and return a text error when it fails. Checking the full decode would also catch broken chunk CRCs, which `DecodeConfig` alone may not.

## Version

Crush v1.0.0 (checked the same code on `main` at a5130690).
