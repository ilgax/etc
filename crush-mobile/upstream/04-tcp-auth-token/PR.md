# feat(server): optional bearer token authentication

## Problem

`crush server --host tcp://...` has no authentication. The docs say it
plainly: anyone who can reach the port can do anything you can do in Crush.
Unix sockets are protected by file permissions, but TCP is the only option for
clients that live on another machine (a phone over Tailscale, a reverse
proxy), and today that means exposing a shell-capable API to the whole network.

## What this does

An opt-in shared secret:

- The server takes a token from `--token-file <path>`, then
  `CRUSH_SERVER_TOKEN_FILE`, then `CRUSH_SERVER_TOKEN` (first one set wins; a
  broken higher source is an error, never a silent fall back to a weaker one).
- When a token is set, every request except `GET /v1/health` needs
  `Authorization: Bearer <token>`. Otherwise: `401`, `WWW-Authenticate: Bearer`
  and the usual `{"message": ...}` body. This includes the SSE endpoint.
- Crush's own client (TUI, `crush run`, the version check, ...) sends the token
  when given the same flag/variables. `--token-file` is also forwarded to a
  server a client spawns on demand.
- `crush server --generate-token <path>` writes 32 random bytes (base64url,
  `0600`, never overwrites) and exits. Cheap, and avoids people reaching for
  `echo secret`. `openssl rand` is documented as the alternative.
- Starting on TCP without a token still works, but logs a warning.

## Design notes

- Middleware sits after the existing cross-origin/Host check, so browser and
  DNS-rebinding requests are rejected first. It follows the `crossOriginHandler`
  pattern.
- Comparison is `crypto/subtle.ConstantTimeCompare` over SHA-256 digests of
  both sides, so neither the contents nor the length of the token leaks through
  timing. Only the digest is kept in memory on the server.
- Only health is exempt: it reveals nothing but liveness and clients poll it
  before they can authenticate. `/v1/version` is not exempt (it names the exact
  build), nor are the docs. Easy to loosen if maintainers prefer.
- Token files must not be accessible to group/other on Unix (`ssh` style
  check); the server and client refuse to start otherwise rather than warn,
  because a warning on a secret scrolls past. No-op on Windows, where modes do
  not describe access.
- Tokens must be 16+ printable ASCII characters, surrounding whitespace is
  trimmed.
- The token is never logged; rejections log method and path only. The raw env
  value is supported but documented as second best (leaks to child processes).
- Client: `VersionInfo` and `GetGlobalConfig` did not check the status code and
  would have decoded a 401 body into a zero value; they now do. 401 maps to a
  new `ErrUnauthorized` whose message points at the token settings.

## Security considerations

- Plain HTTP does not encrypt the token. The docs say to use it over loopback,
  an SSH tunnel, a VPN such as Tailscale, or behind a TLS reverse proxy.
- This is a single shared secret: no per-client identity, rotation or revocation
  beyond replacing the file and restarting. It is meant to close the "anyone on
  the network" hole, not to be a full auth system.
- No rate limiting or lockout on failed attempts. With a 256-bit generated
  token that is not meaningful; short user-chosen tokens are limited by the
  16-character minimum only.
- On Unix sockets/named pipes a token is optional and enforced if set (defense
  in depth); no warning there.

## Compatibility

Fully backward compatible: with no token configured nothing changes except the
startup warning on TCP. New flags and variables only. Clients with a token talk
to token-less servers fine (header ignored).

## Testing

- `internal/server/auth_test.go`: missing/wrong/right token, wrong scheme,
  prefix/suffix of the token, case-insensitive scheme, health exempt (and only
  `GET`), docs and unknown routes gated, SSE endpoint, Unix-socket enforcement,
  401 body and headers, digest comparison, source precedence, no fall through,
  validation, file permission check, `--generate-token` helper.
- `internal/client/auth_test.go`: real TCP server and the real client, with no
  token, a wrong token and the right token, including `SubscribeEvents`.
- `go test ./internal/server/... ./internal/client/... ./internal/cmd/...
  ./internal/workspace/...`, `go vet`, `go build ./...` pass.
- `golangci-lint run --new-from-rev=main ./internal/...`: 0 issues.

## Open questions for maintainers

1. Should a token be mandatory on TCP (refuse to start without one, with an
   explicit `--insecure`/opt-out)? I kept this opt-in to avoid breaking existing
   setups; the warning is the first step.
2. Should `/v1/version` be exempt like health? I chose not to.
3. Is `--generate-token` welcome, or should it be docs only?
4. Should the minimum token length / charset rules be looser or dropped?
5. Windows: should we check the file ACL instead of skipping the permission
   check?
