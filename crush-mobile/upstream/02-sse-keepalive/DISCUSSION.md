# Keepalives on the server's event stream

A quiet workspace sends nothing on `GET /v1/workspaces/{id}/events`. Mobile networks, NAT tables and reverse proxies drop connections that stay silent, and neither side notices until the next write fails. A client on cellular can sit on a dead stream for minutes.

Proposed change:

- After 15 seconds without a write, the stream sends an SSE comment, `: keepalive`. A busy stream sends none.
- It's written from the handler's existing loop, the only writer, so it can't land inside an event.
- `CRUSH_SERVER_KEEPALIVE` sets the interval in seconds; `0` turns it off.
- Crush's client ignores comment lines (it currently logs them as invalid).

Comments are part of the SSE format, so standard parsers ignore them. This is independent of #4373 (resuming a dropped stream): keepalives help a client notice a drop quickly, resume helps it recover. Both touch the stream handler, so whichever lands second needs a small rebase. A tested branch is ready: https://github.com/ilgax/crush/tree/feat/sse-keepalive

Questions:

1. Is this welcome?
2. Is 15 seconds a good default?
3. Environment variable only, or also an `options.experimental` setting?
