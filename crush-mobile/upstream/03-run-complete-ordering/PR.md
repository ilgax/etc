# fix(app): deliver run_complete after the reply's message events

- [x] I have read [`CONTRIBUTING.md`](https://github.com/charmbracelet/.github/blob/main/CONTRIBUTING.md).
- [ ] I have created a discussion that was approved by a maintainer (for new features). Not needed: this is a bug fix.

On the event stream, a run's `run_complete` can arrive before the last `message` update of the reply it ends. Clients that stop at `run_complete` are left with a reply that is missing its final text and finish part. This makes `run_complete` go out behind every message event published before it.

I found no existing issue for this. #3036 fixed a similar drain race in `RunNonInteractive`, but that is a different path.

## Steps to reproduce

The window is small with a real model, so the regression test scripts a run: it streams assistant updates through a real `message.Service`, flushes, then publishes `RunComplete`, all behind the real SSE endpoint.

1. Check out the branch: `git fetch https://github.com/ilgax/crush fix/run-complete-ordering && git checkout FETCH_HEAD`
2. Put the old wiring back in `NewForTestWithMessages` (`internal/app/testing.go`), replacing the `if msgs != nil { ... } else { ... }` block with:
   ```go
   if msgs != nil {
   	app.subscribe(eventsCtx, "messages", msgs.Subscribe)
   }
   app.subscribe(eventsCtx, "run-completions", app.runCompletions.Subscribe)
   ```
3. `go test -count=100 -run TestE2E_RunCompleteFollowsFinalMessageUpdate ./internal/server/`

Before (`origin/main` at 2c6613af plus that test): it fails 94 to 100 times out of 100:

```
--- FAIL: TestE2E_RunCompleteFollowsFinalMessageUpdate (0.00s)
    e2e_runcomplete_order_test.go:168:
        Error:      	Should be true
        Messages:   	run_complete arrived before the final message update
FAIL
```

After (the branch as pushed): `go test -race -count=300 -run TestE2E_RunCompleteFollowsFinalMessageUpdate ./internal/server/` passes.

## Cause

The agent writes and flushes the final message (`messages.Update`, then `FlushAll`, which publishes on the message broker) and only then publishes `RunComplete` on the run-completion broker. Each broker reaches the shared `app.events` broker, and so the SSE stream, through its own fan-in goroutine (`messages` and `run-completions` in `App.setupEvents`). Nothing orders the two goroutines, so the run completion can win.

## Fix

- `pubsub`: `Broker.SubscribeWithBarrier` returns a subscription and a barrier function. The barrier queues a marker behind what is already queued and returns once the pump has handed everything before it to the consumer. It gives up when its context ends, the subscription ends, or the queue stays full for the must-deliver timeout, so a stuck consumer cannot hold a run completion back for long.
- `message.Service` gains `SubscribeWithBarrier` (the one implementation already has it through its broker).
- `app`: `subscribeMessagesAndRunCompletions` replaces the two separate subscriptions. A run completion first waits on the barrier, then goes out through the message fan-in goroutine itself, behind the message events that goroutine already holds.

## What doesn't change

- Message events are published and coalesced as before. Run completions are still must-deliver.
- No change to the wire format, the docs, or the agent.
- Other events are not ordered against each other.

## Testing

Run on 2026-12-09 against `origin/main` at 2c6613af:

```
go build ./...                                                          ok
go vet ./internal/app/ ./internal/pubsub/ ./internal/message/ ./internal/server/   ok
go test -race ./internal/pubsub/... ./internal/message/... ./internal/app/... ./internal/server/... ./internal/client/... ./internal/agent/ ./internal/backend/...   ok
golangci-lint run --new-from-rev=origin/main ./...                      0 issues
```

New tests:

- `internal/server/e2e_runcomplete_order_test.go`: the scenario above. It asserts the final message event (with the finish part) arrives before `run_complete`, and that nothing for the reply trails it.
- `internal/pubsub/broker_test.go`: the barrier waits for earlier events, returns when its context ends, and returns on a shut-down broker.

`gofumpt` can't parse the generic methods in `internal/app/app.go`, which is already the case on `main`, so the change is checked with Go 1.27's `gofmt -l` (clean) and formatted by hand.

## Open questions

- Happy to restructure if a single ordered fan-in, or a guarantee closer to the message service, fits better.
