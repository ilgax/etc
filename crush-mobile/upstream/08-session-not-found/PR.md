# fix(server): return 404 for unknown sessions

## Bug

Asking the server for a session ID that does not exist answers `500` with
`{"message":"sql: no rows in result set"}`:

- `GET /v1/workspaces/{id}/sessions/{sid}`
- `PUT /v1/workspaces/{id}/sessions/{sid}`
- `DELETE /v1/workspaces/{id}/sessions/{sid}`
- `GET /v1/workspaces/{id}/agent/sessions/{sid}`
- `POST /v1/workspaces/{id}/agent/sessions/{sid}/summarize`

Other routes with a session ID answered `200` with an empty result, so a
client could not tell a typo or a deleted session from an empty one.

## Root cause

`session.Service` returns the `sql.ErrNoRows` from sqlc as is, and
`handleError` in `internal/server/proto.go` only maps the `backend.Err*`
sentinels, so it fell through to 500.

## Fix

- `session.ErrNotFound` ("session not found"). `Get`, `Save`, `SetChannel` and
  `Delete` return it for a missing row. The error also unwraps to
  `sql.ErrNoRows`, so the existing `errors.Is(err, sql.ErrNoRows)` checks in the
  agent keep working.
- `handleError` maps it to `404` with the fixed body
  `{"message":"session not found"}`, however deep it was wrapped on the way up.
- Client: see below.
- `docs/server/02-api.md`: the 404 row and the recovery paragraph now say to
  check `message`.

## Routes

Only routes that already read or changed the session row now answer 404. The
rest keep their behavior; changing it would be a separate decision.

| Route | Before | After |
| --- | --- | --- |
| `GET sessions/{sid}` | 500 | 404 |
| `PUT sessions/{sid}` | 500 | 404 |
| `DELETE sessions/{sid}` | 500 | 404 |
| `GET agent/sessions/{sid}` | 500 | 404 |
| `POST agent/sessions/{sid}/summarize` | 500 | 404 |
| `GET sessions/{sid}/history` | 200 `[]` | unchanged |
| `GET sessions/{sid}/messages` | 200 `[]` | unchanged |
| `GET sessions/{sid}/messages/user` | 200 `[]` | unchanged |
| `GET sessions/{sid}/filetracker/files` | 200 `[]` | unchanged |
| `POST sessions/{sid}/auto-approve` | 200 | unchanged |
| `POST agent/sessions/{sid}/cancel` | 200 | unchanged |
| `POST agent/sessions/{sid}/model` | 200 | unchanged |
| `GET agent/sessions/{sid}/prompts/queued` | 200 `0` | unchanged |
| `GET agent/sessions/{sid}/prompts/list` | 200 | unchanged |
| `POST agent/sessions/{sid}/prompts/clear` | 200 | unchanged |
| `POST agent/sessions/{sid}/notes` | 200 | unchanged |
| `GET agent/sessions/{sid}/jobs/running` | 200 `0` | unchanged |
| `POST agent/sessions/{sid}/shell` | 200 | unchanged |
| `POST current-session` | 200 | unchanged |

Why the unchanged ones stay:

- The list-style reads and `cancel`, `queued`, `prompts/*` and `jobs/running`
  have nothing to fail on and are cheap to poll; a deleted session simply has
  nothing in it.
- `model` is the TUI's model picker. If another window deleted the session, a
  404 would now stop the pick from also saving the default model.
- `shell` already treats a missing session as "run the command, skip saving it"
  on purpose (`shell.PersistOutput`).
- `auto-approve`, `notes` and `model` write only in-memory state keyed by the
  ID. They would be better off checking the session, but that changes
  behavior for working clients, so I left it out here.
- `current-session` is a presence report and may name a session this window
  still shows after another one deleted it.

## Client compatibility

The server already uses 404 for a missing workspace, and the client treats
`client.ErrNotFound` (any 404) as "the server forgot this workspace". The
event subscription loop re-registers the workspace on it, and
`AgentReadyErr` turns it into `ErrWorkspaceGone`.

Re-registering cannot bring a session back, so a session 404 must not look
like that. `checkStatus` now looks at the message: `session not found` becomes
the new `client.ErrSessionNotFound` and is not an `ErrNotFound`. Everything
else keeps its meaning.

Today only the subscription (`SubscribeEvents`) and the agent info calls can
trigger recovery, and none of them takes a session ID, so no existing path
recovers on a session 404. `GetSession` and `GetAgentSessionInfo` did not go
through `checkStatus` at all; they now do, so callers can match
`ErrSessionNotFound`. Their errors read `status code 404: session not found`.

Third-party clients that treat any 404 as "workspace gone" should check
`message`; the docs say so.

## Tests

- `internal/server`: `TestUnknownSessionRoutes` drives every route above, over
  a real database, with an unknown ID. It checks 404 and the message for the
  five routes that changed and the previous answer for the others, and that
  the five still work for an existing session.
- `internal/session`: `TestMissingSessionIsErrNotFound` covers the translation
  for each call, the message, and that `sql.ErrNoRows` is still in the chain.
- `internal/client`: `TestCheckStatus_SessionNotFoundIsNotWorkspaceLoss`.
- `internal/workspace`: `TestClientWorkspace_SessionNotFoundIsNotWorkspaceGone`
  runs the subscription against a server that answers every session call with
  the 404, and checks that the workspace is not re-registered.

```
go build ./...
go vet ./internal/server/... ./internal/session/... ./internal/client/... ./internal/workspace/...
go test -race -count=1 ./internal/server/... ./internal/backend/... ./internal/session/... \
  ./internal/client/... ./internal/workspace/... ./internal/cmd/... ./internal/app/... ./internal/agent/
golangci-lint run --new-from-rev=origin/main ./internal/...   # 0 issues
```
