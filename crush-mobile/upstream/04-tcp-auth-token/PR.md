# feat(server): optional bearer token authentication

- [x] I have read [`CONTRIBUTING.md`](https://github.com/charmbracelet/.github/blob/main/CONTRIBUTING.md).
- [x] I have created a discussion that was approved by a maintainer (for new features). Approved in https://github.com/charmbracelet/crush/discussions/4107#discussioncomment-20206697.

Adds an optional shared token to `crush server`. When `CRUSH_SERVER_AUTH_TOKEN` is set, the server answers `401` to every request that doesn't carry it as `Authorization: Bearer <token>`, except `GET /v1/health`. Crush's own client sends the token from the same variable. If the variable isn't set, nothing changes.

## Context

This is what #4092 asked for (thanks @sadi21863-bit), later moved to discussion #4107 and approved there. The client/server docs added in #4322 and #4530 describe TCP as having no authentication and recommend binding to `127.0.0.1`; this adds an opt-in way to require a token when that isn't enough. Happy to adapt or close it if TCP should stay unauthenticated or this should be solved another way.

## What changes

- New `CRUSH_SERVER_AUTH_TOKEN` environment variable, read by `crush server` and by the client commands (including the version check and the server restart check). A server the client spawns inherits it.
- New `authHandler` in `internal/server/auth.go`, installed after the existing cross-origin check. Rejections return `401`, `WWW-Authenticate: Bearer` and the usual `{"message": ...}` body. The event stream is covered like any other route.
- Tokens are compared as SHA-256 digests with `crypto/subtle`.
- `client.SetAuthToken`, and a new `client.ErrUnauthorized` for `401` responses.
- `VersionInfo` and `GetGlobalConfig` now check the response status. Before, a `401` (or any error) body would have been decoded into an empty value.
- Docs: the Security section, address table and environment variable table in `docs/server/03-configuration.md`, and a short note with a `curl` example in `docs/server/api/index.md`.

## What doesn't change

- Default behavior: with no token set, requests are handled exactly as before.
- Unix sockets and named pipes work as before. A token is also enforced there if one is set.
- Health stays open, so readiness probing works without a token.
- No new dependencies, flags or config file options.

## Security notes

- Plain HTTP doesn't encrypt the token. The docs say to use loopback, an SSH tunnel, a VPN such as Tailscale, or a reverse proxy with TLS.
- It is a single shared secret, on purpose. There are no per-client identities, rotation or revocation beyond changing the variable and restarting.
- There is no rate limiting. Use a long random token (the docs show `openssl rand -base64 32`).
- Environment variables are visible to child processes of the server and client. This is the same trade-off as the other `CRUSH_*` variables.

## Testing

Run on 2026-12-09 against `origin/main` at 2c6613af:

```
go build ./...                                                          ok
go vet ./internal/server/... ./internal/client/... ./internal/cmd/...   ok
go test -race ./internal/server/... ./internal/client/... ./internal/cmd/... ./internal/workspace/...   ok
golangci-lint run --new-from-rev=origin/main ./...                      0 issues
```

`go vet ./...` reports one existing warning in `internal/csync/maps.go`, which this change doesn't touch.

New tests:

- `internal/server/auth_test.go`: missing, wrong, partial and right tokens, wrong scheme, case-insensitive scheme, health exempt (only for `GET`), docs, events and unknown routes gated, Unix socket, no token set.
- `internal/client/auth_test.go`: the real client against a real TCP server with no token, a wrong token and the right token, including the event stream.

## Open questions

1. Is `CRUSH_SERVER_AUTH_TOKEN` the right name? It follows the other `CRUSH_SERVER_*` variables and the name suggested in #4092.
2. Should `/v1/version` be open like health? I left it gated because it names the exact build.
3. Should a token be required on TCP in the future? I kept it opt-in so existing setups keep working.

## Possible follow-ups

Left out to keep this small, and happy to add any of them:

- A `--token-file` flag and `CRUSH_SERVER_AUTH_TOKEN_FILE`, so the secret doesn't have to live in the environment.
- A `crush server --generate-token` helper.
- A startup warning when listening on TCP without a token.
