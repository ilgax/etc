# feat(server): send keepalives on the event stream

- [x] I have read [`CONTRIBUTING.md`](https://github.com/charmbracelet/.github/blob/main/CONTRIBUTING.md).
- [ ] I have created a discussion that was approved by a maintainer (for new features). <!-- tick and link once approved -->

Sends an SSE comment, `: keepalive`, on an event stream that has been idle for 15 seconds, so a dead connection is noticed and a live one isn't dropped by the network in between.

## Context

A quiet workspace sends nothing on its event stream. Mobile networks, NAT tables and reverse proxies drop connections that stay silent for a while, and neither side finds out until the next write fails. A client on cellular can sit on a dead stream for minutes before it notices. Discussed in <!-- discussion link -->.

## What changes

- The event stream handler writes `: keepalive` when the stream has been idle for 15 seconds. The timer restarts after every write, so a busy stream sends none.
- The write happens in the handler's existing select loop, which is the only writer, so a comment can't land inside an event and there's no new locking. It flushes like an event does, and a failed write ends the stream the same way.
- New `CRUSH_SERVER_KEEPALIVE` environment variable: the interval in seconds, `0` turns keepalives off. It's read once at startup, like the other timeouts. There is no `options.experimental` entry for it; one can be added to match `server_detach_grace`.
- Crush's own client logged every line without a `data:` prefix as "Invalid event format". It now ignores comment lines.
- Docs: the Events section of `docs/server/02-api.md` and the environment variable table in `docs/server/01-index.md`.

## What doesn't change

- Events themselves: same `data:` lines, no new fields or event types.
- Comments are part of the SSE format, so `EventSource` and any conforming parser ignore them. The docs say to ignore lines that start with a colon.
- Older Crush clients log a warning for each keepalive (one per 15 s of idle) until they're updated. Nothing else happens.

## Testing

Run on 2026-12-07 against `origin/main` at 370a12fc:

```
go build ./...                                            ok
go vet ./internal/server/ ./internal/client/              ok
go test -race ./internal/server/ ./internal/client/       ok
golangci-lint run --new-from-rev=origin/main ./...        0 issues
```

New tests:

- `TestSSEKeepaliveSentOnIdleStream`: a keepalive arrives on an idle stream (50 ms interval).
- `TestSSEKeepaliveDisabled`: nothing arrives with `0`.
- `TestSSEKeepaliveDoesNotSplitEvents`: 200 events with a 1 ms interval; every block on the wire is either one whole `data:` line or one whole comment.
- `TestKeepaliveFromEnv`: default, `0`, invalid and negative values.
- `TestSubscribeEventsIgnoresComments` in the client.

## Open questions

1. Is 15 seconds a good default? It's below common proxy and NAT idle timeouts (30–60 s) and costs a few bytes per idle stream.
2. Environment variable only, or also an `options.experimental` setting?
