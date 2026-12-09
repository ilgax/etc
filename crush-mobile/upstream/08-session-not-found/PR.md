# fix(server): return 404 for unknown sessions

- [x] I have read [`CONTRIBUTING.md`](https://github.com/charmbracelet/.github/blob/main/CONTRIBUTING.md).
- [ ] I have created a discussion that was approved by a maintainer (for new features). Not needed: this is a bug fix.

Asking the server for a session that doesn't exist answers `500` with the raw database error `sql: no rows in result set`. This returns `404` with `{"message":"session not found"}` instead, so a client can tell a missing session from a server failure.

I found no existing issue for this.

## Steps to reproduce

```
crush server --host tcp://127.0.0.1:18461 &
ws=$(curl -s http://127.0.0.1:18461/v1/workspaces \
  -d "{\"path\":\"$PWD\",\"client_id\":\"$(uuidgen)\"}" | jq -r .id)
B=http://127.0.0.1:18461/v1/workspaces/$ws
curl -s -w ' [%{http_code}]\n' $B/sessions/no-such-session
curl -s -w ' [%{http_code}]\n' -X DELETE $B/sessions/no-such-session
curl -s -w ' [%{http_code}]\n' $B/agent/sessions/no-such-session
curl -s -w ' [%{http_code}]\n' -X PUT $B/sessions/no-such-session -d '{"id":"no-such-session","title":"x"}'
```

Before (`origin/main` at 2c6613af), each line prints:

```
{"message":"sql: no rows in result set"}
 [500]
```

After (this branch), each line prints:

```
{"message":"session not found"}
 [404]
```

`POST /v1/workspaces/{id}/agent/sessions/{sid}/summarize` fails the same way once an agent is configured; the test below covers it. An unknown workspace still answers `404` with `workspace not found`.

## Cause

`session.Service` returns the `sql.ErrNoRows` from sqlc as is, and `handleError` in `internal/server/proto.go` only maps the `backend.Err*` sentinels, so it falls through to `500`.

## Fix

- `session.ErrNotFound`. `Get`, `Save` and `Delete` return it for a missing row. The error still wraps `sql.ErrNoRows`, so the existing `errors.Is(err, sql.ErrNoRows)` checks in the agent keep working.
- `handleError` maps it to `404` with the fixed message `session not found`, however deep it was wrapped on the way up.
- Docs: in `docs/server/api/index.md` the `404` row now says "workspace or session; `message` says which" and the `500` row no longer lists a missing session; in `docs/server/api/02-workspaces.md` the workspace-recovery paragraph names the `workspace not found` message.

## What doesn't change

- Only routes that already failed with the database error change: `GET`, `PUT` and `DELETE` on `sessions/{sid}`, `GET agent/sessions/{sid}` and `POST agent/sessions/{sid}/summarize`. Routes that answer `200` with an empty result for an unknown session keep doing so.
- The client is untouched. Its `ErrNotFound` (any `404`) means "the server forgot this workspace", and only calls that already use `checkStatus` act on it. None of them takes a session ID on a route changed here (`GetSession`, `GetAgentSessionInfo` and the other changed calls check `StatusCode != 200` themselves), so no client behavior changes.

## Testing

Run on 2026-12-09 against `origin/main` at 2c6613af:

```
go build ./...                                                                ok
go vet ./internal/server/ ./internal/session/ ./internal/client/             ok
go test -race ./internal/session/... ./internal/server/... ./internal/client/... ./internal/backend/... ./internal/workspace/... ./internal/agent/   ok
golangci-lint run --new-from-rev=origin/main ./...                            0 issues
```

New tests, both fail on `origin/main` and pass here:

- `internal/server/session_notfound_test.go`: the five routes above, over a real database, answer `404` / `session not found` for an unknown ID and `200` for an existing one.
- `internal/session/session_test.go`: `Get`, `Save` and `Delete` return `ErrNotFound`, and `Get` still matches `sql.ErrNoRows`.

## Possible follow-ups

Left out to keep this small, and happy to add any of them:

- A `client.ErrSessionNotFound` that is not an `ErrNotFound`, if client calls that take a session ID start using `checkStatus`, so a missing session isn't mistaken for a lost workspace.
- `404` for the routes that answer `200` for unknown sessions (`auto-approve`, `notes`, `model`, the list-style reads). That changes behavior for working clients, so it is left out here.
