# Keepalives on the server's event stream

The [Events docs](https://github.com/charmbracelet/crush/blob/main/docs/server/api/03-events.md) say the server sends no keepalives, so a quiet workspace sends nothing at all. Mobile networks, NAT tables and reverse proxies drop connections that stay silent, and neither side notices until the next write fails. This came up while building a mobile client for `crush server`: on cellular, a stream can be dead for minutes before anything notices.

Proposal:

- After 15 s without a write, send an SSE comment, `: keepalive`. Busy streams send none.
- Written from the handler's existing loop (the only writer), so it can't split an event.
- `CRUSH_SERVER_KEEPALIVE` sets the interval in seconds; `0` turns it off.
- Crush's client ignores comment lines (today it logs them as invalid).

Comments are part of SSE, so standard parsers already ignore them. It complements #4373: keepalives make a drop noticed quickly, resume recovers from it.

Tested branch: https://github.com/ilgax/crush/tree/feat/sse-keepalive

1. Is this welcome?
2. Is 15 s a good default?
3. Env var only, or also `options.experimental`?
