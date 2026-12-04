# feat(server): send keepalives on the event stream

## Why

A quiet workspace sends nothing on its event stream. Mobile networks, NAT
tables and reverse proxies drop connections that stay silent for a while, and
neither side finds out until the next write fails. A phone on cellular can sit
on a dead stream for minutes before it notices.

## What changed

- The event stream handler writes an SSE comment, `: keepalive`, when the
  stream has been idle for 15 seconds. The timer restarts after every write, so
  a busy stream sends none.
- The write happens in the handler's existing select loop, which is the only
  writer, so a comment can't land inside an event and there's no new locking.
  It flushes like an event does and a failed write ends the stream the same way.
- `CRUSH_SERVER_KEEPALIVE` sets the interval in seconds; `0` turns keepalives
  off. It's read once when the server starts, like the other timeouts. I didn't
  add an `options.experimental` entry for it; say if you'd like one to match
  `server_detach_grace`.
- Crush's own client logged any line without a `data:` prefix as
  "Invalid event format". It now ignores comment lines.
- Docs: the Events section of `02-api.md` and the environment variable table in
  `01-index.md`.

## How I tested it

- `TestSSEKeepaliveSentOnIdleStream`: a keepalive arrives on an idle stream
  (50ms interval).
- `TestSSEKeepaliveDisabled`: nothing arrives with `0`.
- `TestSSEKeepaliveDoesNotSplitEvents`: 200 events with a 1ms keepalive
  interval; every block on the wire is either one whole `data:` line or one whole
  comment.
- `TestKeepaliveFromEnv`: default, `0`, invalid and negative values.
- `TestSubscribeEventsIgnoresComments` in the client.
- `go test -race ./internal/server/... ./internal/client/...`, plus `backend`
  and `workspace`.

## Compatibility

Comments are part of the SSE format, so `EventSource` and any conforming parser
ignore them. A hand-rolled client that treats every non-`data:` line as an error
would now see these; the docs say to ignore lines starting with a colon. Older
Crush clients log a warning for each keepalive (harmless, every 15s of idle)
until they're updated. No wire change for events themselves.
