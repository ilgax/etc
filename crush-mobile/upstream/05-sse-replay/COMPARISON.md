# 05 vs charmbracelet/crush#4373

**Status:** 05 is dropped in favor of #4373. Suggestions for #4373 are in `REVIEW-4373.md`.

#4373 "feat(server): let event streams resume after a dropped connection" by taciturnaxolotl, opened 2026-11-21, head 4de45a6f, based on `main` at 2c6613af (checked 2026-12-09). Same idea as 05: `id: <epoch>-<seq>` lines, resume with `Last-Event-ID` or `?last_event_id=`, a resync event when that's impossible.

## Only in #4373

- Buffer bounded by count (1000), age (5 min) and encoded size (16 MiB), pruned every 30 s; an event too big to buffer is live-only.
- Events encoded once and shared by every stream and replay.
- Each stream has its own queue; a stalled client is dropped without holding back others.
- Client session changes and the host theme are sequenced too; the snapshot after a replay can't be overridden by an older replayed one.
- The resync event carries the latest event ID, so the next reconnect resumes instead of resyncing again.
- Go client gains `SubscribeEventStream` for resuming clients.

## Only in 05

- Updates of the same message replace each other in the buffer, so a long streaming turn takes one slot. #4373 stores every update it receives, so a streaming turn can use up the 1000-event window.
- Replay never fails open: a client that hasn't reported a session gets no permission requests or questions replayed. #4373 replays through the live filter, which fails open for such clients.
- A prompt whose resolving notification is in the same replay window is dropped with it, so a client doesn't see a dialog open and close. #4373 replays both.
- Pinentry/ssh prompts: only still-pending ones are replayed.
- Live `tool_progress` isn't buffered. #4373 doesn't appear to exclude it.
- Docs updated (Events, "When you connect", environment variable). #4373 changes no docs.
- Buffer size configurable (`CRUSH_SERVER_REPLAY_BUFFER`).

## Same in both

Epoch random per workspace instance; replay and live subscription taken atomically (no gaps or duplicates); TUI and `crush run` keep refetching on reconnect.
