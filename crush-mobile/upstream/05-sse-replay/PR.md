# feat(server): let clients resume the event stream

## Why

When an event stream drops, the server forgets what it sent. The client
reconnects and has to refetch everything it shows, because it can't tell what it
missed. On a phone that moves between Wi-Fi and cellular, or sits behind a proxy
that drops idle connections, that happens a lot, and every time costs a round of
requests and a flicker.

## What changed

- Each event in a workspace gets a number that goes up. The stream writes it as
  an `id:` line, `id: <epoch>-<n>`, before the `data:` line. The epoch is random
  per event log (it's created with the workspace's first stream), so an ID from
  another server run can't be mistaken for one from this run.
- The workspace keeps the last 1024 events (`CRUSH_SERVER_REPLAY_BUFFER`; `0`
  turns replay off). Updates of the same message replace each other in the
  buffer, like they do for a slow subscriber today, so a streaming turn takes
  one slot instead of flushing everything else out. Live `tool_progress` isn't
  kept.
- A client that connects with `Last-Event-ID` (or `?last_event_id=` for clients
  that can't set headers; the header wins) gets the events after that ID, then
  live events. The snapshot of the buffer and the live subscription happen under
  one lock, so nothing is skipped or sent twice.
- When the server can't resume (`too_old`: the events fell out of the buffer;
  `unknown_id`: wrong epoch, a number from the future, or malformed), it sends
  one `{"type":"resync_required","payload":{"reason":"..."}}` event with no
  `id:` line and carries on live. The client refetches, like it does after a
  reconnect today.
- Scoping is kept. Replayed events go through the same session filter as live
  ones, with one difference: replay never fails open. A client that hasn't
  reported a session yet gets no permission requests or questions in a replay;
  it gets its session's pending prompts when it reports one (that's what
  `current-session` already does). A prompt whose resolving notification is in
  the same replay window is dropped along with it, so a client never sees a
  dialog open and close. Password and passphrase prompts (pinentry, ssh) are
  unscoped today and stay that way: a still-pending one is replayed, a resolved
  one isn't. No secret is stored; these events only carry the prompt text and
  key details that already go to every client.
- How events get their numbers: one goroutine per workspace subscribes to the
  app's events, numbers them in order, buffers them and fans them out to the
  streams. This also means a stream's live events no longer come straight from
  the app's broker. Slow streams are handled the same way (drop, then close the
  stream via the overflow signal), except that live events of a stream are no
  longer coalesced. If the log itself falls 4096 events behind, it starts a new
  epoch and closes the streams, so every client refetches rather than miss
  events silently.
- Crush's own client is unchanged apart from skipping the new `id:` lines. The TUI
  already refetches whenever its stream was re-established, and teaching it to
  skip that when the stream resumed means changing what "connection recovered"
  means in the UI. That seemed like a separate change; the server side is
  what mobile clients need.
- Docs: Events and "When you connect" in `02-api.md`, the environment variable
  table in `01-index.md`.

## How I tested it

- `internal/backend/eventlog_test.go`: IDs increase; replay after a given ID;
  24 resumers racing 4 publishers (1000 events) each see every event once, in
  order; too-old and unknown/foreign/malformed IDs ask to resync; size `0`;
  replaced updates don't use up the buffer; tool progress isn't kept; open,
  resolved and already-seen prompts; reset ends streams and invalidates IDs.
- `internal/server/sse_replay_test.go`, through HTTP: ids on the wire; no
  replay or resync on a plain connect; resume by header and by query; a stream
  dropped and resumed over and over under concurrent publishing sees 400
  events once each, in order; `too_old` and `unknown_id`; scoping on replay
  (viewer of A, viewer of B, a client with no reported session; a resolved
  prompt isn't replayed).
- `TestE2E_StalledStreamClosedOnOverflow` now waits for the log to have
  recorded the burst before it resumes the stalled writer. The log records
  asynchronously, so resuming right after the last publish raced it.
- `go test -race ./internal/server/... ./internal/backend/... ./internal/client/...
  ./internal/pubsub/... ./internal/proto/...`; `workspace` and `config` without
  `-race`.
- `golangci-lint run --new-from-rev=main ./internal/...`: 0 issues.

## Compatibility

- Clients that ignore `id:` lines (anything built on a standard SSE parser) are
  unaffected, and a connection without `Last-Event-ID` behaves as before.
- A hand-rolled client that treats unknown fields as errors would see `id:`
  lines. The docs list them. Crush's client now skips them; older Crush clients
  log "Invalid event format" for each one until they're updated.
- `resync_required` is only sent to clients that asked to resume, so no
  existing client receives an event type it doesn't know.
- Memory: up to 1024 buffered events per workspace that has had a stream.
  Events are kept as they are, not copied, and replaced updates are released.
  A workspace full of large tool results holds those results a little longer.
  Lower `CRUSH_SERVER_REPLAY_BUFFER` if that matters.
- The epoch is per event log rather than per server start. It's a superset
  (a new server has new logs), and it also invalidates IDs if the log restarts.
