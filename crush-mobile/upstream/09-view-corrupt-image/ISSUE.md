# A corrupt image read by `view` breaks the session for good

## What happens

The `view` tool attaches an image file's bytes after only sniffing the first bytes for the MIME type (`internal/agent/tools/view.go`, `sniffImageMimeType`). The image is never decoded, so a file that starts with the PNG signature but is otherwise broken is accepted and stored in the session history.

The provider then rejects the request, and because the image is in the history, every later prompt in that session fails the same way, whatever is typed:

```
stream error: input_image image_url could not parse image: Format error decoding Png:
CRC error: expected 0x89509693 have 0x22c48a4e while decoding ChunkType { type: IHDR, ... } chunk.
```

Another provider answered the same session with `Bad Request: Invalid image attachment format. Please make sure the image is valid and has a supported format.`

There is no way to recover the session from inside Crush:

- Switching to another vision model fails the same way.
- Switching to a model without vision works (`preparePrompt` drops the image), but summarizing there does not clear it when the image is inside the recent tail that compaction keeps verbatim (`compaction.tail_tokens`, at least 4096 tokens). Back on a vision model, the image is sent again.
- Overwriting or deleting the file does not help, since the bytes are stored in the message.

The only thing that worked was editing `.crush/crush.db` by hand to blank the image in the stored tool result:

```sql
UPDATE messages SET parts = (SELECT json_group_array(CASE WHEN json_extract(p.value,'$.type')='tool_result' AND json_extract(p.value,'$.data.mime_type') LIKE 'image/%' THEN json_set(p.value,'$.data.data','','$.data.mime_type','','$.data.content','The image was corrupt and has been removed.') ELSE json(p.value) END) FROM json_each(messages.parts) p) WHERE session_id='<session id>' AND parts LIKE '%"mime_type":"image/%';
```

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

In `view.go`, fully decode the image before `NewImageResponse` and return a text error when it fails. `image.DecodeConfig` is not enough: it only reads the header and misses broken chunk CRCs. I have a PR ready for this.

That keeps new corrupt images out. Sessions that already hold one would still need a way out, e.g. dropping images that fail to decode when building the request.

## Version

Crush v1.0.0 (checked the same code on `main` at a5130690).
