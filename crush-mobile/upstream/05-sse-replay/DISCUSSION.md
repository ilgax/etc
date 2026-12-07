# Resuming the server's event stream after a reconnect

When an event stream drops, the server keeps no record of what it sent, so a reconnecting client has to refetch everything it shows. Clients that switch between Wi-Fi and cellular or sit behind proxies that drop idle connections reconnect often, and each time costs a round of requests and a flicker.

Proposed change, using the standard SSE mechanism:

- Each event gets an `id: <epoch>-<n>` line. The epoch is random per workspace event log, so IDs from another run are rejected.
- The workspace keeps its last 1024 events (`CRUSH_SERVER_REPLAY_BUFFER`, `0` turns it off). Updates of the same message replace each other, so a streaming turn uses one slot.
- A client that reconnects with `Last-Event-ID` (or `?last_event_id=`) gets the events it missed, then live events, with nothing skipped or duplicated.
- If that isn't possible, it gets one `resync_required` event and refetches, as today.
- Replay keeps the existing session scoping and never fails open. Resolved prompts aren't replayed.
- Connections without `Last-Event-ID` behave as before. Crush's own client keeps refetching for now.

A tested branch is ready: https://github.com/ilgax/crush/tree/feat/sse-replay

Questions:

1. Is resume welcome for the experimental server API?
2. Is 1024 events per workspace a reasonable default for memory?
3. Should Crush's client use resume in a follow-up?
