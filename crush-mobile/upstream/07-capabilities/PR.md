# feat(server): report api_version and capabilities in /v1/version

- [x] I have read [`CONTRIBUTING.md`](https://github.com/charmbracelet/.github/blob/main/CONTRIBUTING.md).
- [ ] I have created a discussion that was approved by a maintainer (for new features). <!-- tick and link once approved -->

Adds `api_version` and `capabilities` to `GET /v1/version`, so clients can check what a server supports instead of pinning an exact Crush version.

## Context

Client/server mode is experimental, and clients outside this repo (editor plugins, a mobile client) have to pin an exact Crush version to know which routes and events exist. This is a small first step toward feature detection. Discussed in <!-- discussion link -->.

## What changes

`GET /v1/version` gets two new fields:

```json
{
  "version": "v0.105.0",
  "commit": "...",
  "build_id": "...",
  "go_version": "go1.26.0",
  "platform": "linux/arm64",
  "api_version": 1,
  "capabilities": ["auto_approve", "background_jobs", "host_context",
                   "host_theme", "permission_mode", "pinentry", "questions",
                   "sse", "ssh_prompts"]
}
```

- `api_version` is an integer starting at 1, bumped only for changes that can break a working client: removing or renaming a route, field or event type, or changing what one means. Additions don't bump it.
- `capabilities` is a sorted, duplicate-free list of optional features. Each is a typed constant in `internal/proto/version.go`, so a new feature is one constant and one line in `proto.Capabilities()`. The initial names cover what exists on `main` today; the docs list the routes and events behind each.
- Docs: a "Versioning and capabilities" section in `docs/server/02-api.md` with the policy, how to feature-detect, and what to do with an older server that leaves both fields out.
- Crush's own client logs `server_api_version` and `client_api_version` next to the existing version fields when it finds a stale server.

## What doesn't change

- The existing fields of `/v1/version`, and every other route.
- Client behavior, apart from the extra log fields.
- The OpenAPI `info.version` (`"1.0"`), to avoid mixing two numbering schemes without agreement.

## Testing

Run on 2026-12-07 against `origin/main` at 370a12fc:

```
go build ./...                                                                  ok
go vet ./internal/proto/ ./internal/server/ ./internal/backend/ ./internal/cmd/   ok
go test -race ./internal/proto/ ./internal/server/ ./internal/backend/ ./internal/cmd/   ok
golangci-lint run --new-from-rev=origin/main ./...                              0 issues
```

New tests:

- `internal/proto`: capabilities sorted and unique, the returned slice is a copy, JSON field names, and a response from an older server still decodes.
- `internal/server`: `GET /v1/version` over HTTP includes both fields, the list is sorted and unique, and the old fields keep their values.

## Open questions

1. Capability names: `host_context` and `host_theme` could be one, and `sse` may be too basic to list.
2. The bump policy for `api_version`.
3. Whether the OpenAPI `info` block should carry the same number.
