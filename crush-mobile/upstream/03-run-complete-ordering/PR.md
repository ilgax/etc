# fix(app): deliver run_complete after the reply's message events

## What I saw

A third-party client (a test harness talking to Crush v0.104.0 over the
workspace SSE stream) sometimes got the `run_complete` event for a run before
the final `message` `updated` event for the assistant reply (the one carrying
the finish part and the final text). `docs/server/02-api.md` reads as if a
reply's message events come first, and clients that stop at `run_complete`
end up with a reply that is missing its last update.

## Why

The agent writes and flushes the final message (`messages.Update` then
`FlushAll`, which publishes on the message broker), and only then publishes
`RunComplete` on the run-completion broker. But each broker reaches the shared
`app.events` broker, and so the SSE stream, through its own fan-in goroutine
(`messages` and `run-completions` in `App.setupEvents`). Nothing orders the
two goroutines, so the run completion can win.

Recent main commits (#4355, #4356, the pending-state change, the stalled
stream writes) touch the message flush and the stream writer, but none of them
change this fan-in, and the regression test below fails on main at 064780fb.

## Versions

- v0.104.0: fails (20 of 20 runs of the test below, copied into a scratch
  checkout with only the test helper added).
- main at 064780fb: fails (every run I tried before the fix).
- With this change: passes, `-count=200`, with and without `-race`.

I did not bisect: the fan-in layout is the same in v0.104.0 and main, so there
is no fixing commit.

## Repro

1. Open a workspace and an SSE stream (`GET /v1/workspaces/{id}/events`).
2. `POST /v1/workspaces/{id}/agent` with a `run_id`.
3. Compare the position of the reply's last `message` event with the
   `run_complete` for that `run_id`. The order is not guaranteed.

The race window is small with a real model, so a deterministic repro needs the
scripted run in the test.

## The change

- `pubsub`: `Broker.SubscribeWithBarrier` returns a subscription plus a
  barrier function. The barrier queues a marker behind what is already queued
  and returns once the pump has handed everything before it to the consumer.
- `app`: `subscribeMessagesAndRunCompletions` waits on that barrier before a
  run completion goes out, and then sends it through the message fan-in
  goroutine itself, behind the message events that goroutine already holds. If
  the message service has no barrier support it falls back to the old wiring.
  `NewForTestWithMessages` lets tests use a real message service.
- Test: `TestE2E_RunCompleteFollowsFinalMessageUpdate` drives a run through a
  real message service and the SSE pipeline and asserts that the final message
  event (with the finish part) arrives before `run_complete` and that nothing
  for the reply trails it.

## Notes for review

- The barrier waits at most the broker's must-deliver timeout for queue space,
  and gives up on a stuck subscriber when its context ends, so a stuck
  consumer cannot hold a run completion back for long.
- Happy to restructure if you would rather have a single ordered fan-in, or
  have the guarantee live closer to the message service.
- `golangci-lint` v2.15 (built with Go 1.26) refuses this repo's Go 1.27
  target, so lint was not run. `gofumpt` can't parse the generic methods in
  `app.go`, so that file was formatted by hand.
