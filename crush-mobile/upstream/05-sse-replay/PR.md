# feat(server): let clients resume the event stream

- [x] I have read [`CONTRIBUTING.md`](https://github.com/charmbracelet/.github/blob/main/CONTRIBUTING.md).
- [ ] I have created a discussion that was approved by a maintainer (for new features). <!-- tick and link once approved -->

Numbers the events of each workspace and keeps the most recent ones, so a client that reconnects with `Last-Event-ID` gets what it missed instead of refetching everything.

## Context

When an event stream drops, the server forgets what it sent. The client reconnects and has to refetch everything it shows, because it can't tell what it missed. A client that moves between Wi-Fi and cellular, or sits behind a proxy that drops idle connections, reconnects often, and each time costs a round of requests and a flicker. Discussed in <!-- discussion link -->.

## What changes

- Each event gets an increasing number, written as an `id:` line, `id: <epoch>-<n>`, before the `data:` line. The epoch is random per event log (created with the workspace's first stream), so an ID from another server run can't be mistaken for one from this run.
- The workspace keeps its last 1024 events. New `CRUSH_SERVER_REPLAY_BUFFER` environment variable; `0` turns replay off. Updates of the same message replace each other in the buffer, as they already do for a slow subscriber, so a streaming turn takes one slot. Live `tool_progress` isn't kept.
- A client that connects with `Last-Event-ID` (or `?last_event_id=` for clients that can't set headers; the header wins) gets the events after that ID, then live events. The buffer snapshot and the live subscription happen under one lock, so nothing is skipped or sent twice.
- When the server can't resume (`too_old`: the events fell out of the buffer; `unknown_id`: another epoch, a number from the future, or malformed), it sends one `{"type":"resync_required","payload":{"reason":"..."}}` event without an `id:` line and carries on live. The client then refetches, as it does after a reconnect today.
- Scoping is kept. Replayed events go through the same session filter as live ones, except that replay never fails open: a client that hasn't reported a session gets no permission requests or questions in a replay, and gets its session's pending prompts once it reports one (what `current-session` already does). A prompt whose resolving notification is in the same replay window is dropped with it, so a client never sees a dialog open and close. Password and passphrase prompts (pinentry, ssh) are unscoped today and stay that way: a pending one is replayed, a resolved one isn't. No secret is stored; these events only carry the prompt text and key details that already go to every client.
- One goroutine per workspace subscribes to the app's events, numbers them in order, buffers them and fans them out to the streams. A stream's live events therefore no longer come straight from the app's broker. Slow streams are handled as before (drop, then close the stream through the overflow signal), except that a stream's live events are no longer coalesced. If the log itself falls 4096 events behind, it starts a new epoch and closes the streams, so every client refetches instead of silently missing events.
- Crush's own client only skips the new `id:` lines. The TUI already refetches whenever its stream is re-established; making it resume instead would change what "connection recovered" means in the UI, which fits better in a separate change.
- `TestE2E_StalledStreamClosedOnOverflow` now waits for the log to record the burst before it resumes the stalled writer, because the log records asynchronously.
- Docs: Events and "When you connect" in `docs/server/02-api.md`, and the environment variable table in `docs/server/01-index.md`.

## What doesn't change

- A connection without `Last-Event-ID` behaves as before, and `resync_required` is only sent to clients that asked to resume, so no existing client receives an event type it doesn't know.
- Clients built on a standard SSE parser ignore `id:` lines. Older Crush clients log "Invalid event format" for each one until they're updated.
- Memory: up to 1024 buffered events per workspace that has had a stream. Events are kept as they are, not copied, and replaced updates are released. A workspace full of large tool results holds them a little longer; a lower `CRUSH_SERVER_REPLAY_BUFFER` limits that.

## Testing

Run on 2026-12-07 against `origin/main` at 370a12fc:

```
go build ./...                                                                                  ok
go vet ./internal/backend/ ./internal/client/ ./internal/proto/ ./internal/pubsub/ ./internal/server/   ok
go test -race ./internal/backend/ ./internal/client/ ./internal/proto/ ./internal/pubsub/ ./internal/server/   ok
golangci-lint run --new-from-rev=origin/main ./...                                              0 issues
```

New tests:

- `internal/backend/eventlog_test.go`: IDs increase; replay after a given ID; 24 resumers racing 4 publishers (1000 events) each see every event once, in order; too-old and unknown, foreign or malformed IDs ask to resync; size `0`; replaced updates don't use up the buffer; tool progress isn't kept; open, resolved and already-seen prompts; a reset ends streams and invalidates IDs.
- `internal/server/sse_replay_test.go`, over HTTP: IDs on the wire; no replay or resync on a plain connect; resume by header and by query; a stream dropped and resumed repeatedly under concurrent publishing sees 400 events once each, in order; `too_old` and `unknown_id`; scoping on replay (viewer of A, viewer of B, a client with no reported session; a resolved prompt isn't replayed).

## Open questions

1. Is 1024 events a sensible default, and should the size also be an `options.experimental` setting?
2. The epoch is per event log rather than per server start. That covers restarts and also invalidates IDs if the log restarts. Is that preferable to a per-process epoch?
3. Should Crush's own client use resume in a follow-up?
