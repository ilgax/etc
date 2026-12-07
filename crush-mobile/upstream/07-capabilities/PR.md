# feat(server): report api_version and capabilities in /v1/version

Client/server mode is experimental, and the clients outside this repo (editor
plugins, a mobile client) currently have to pin an exact Crush version to know
what the server can do. This is a small first step toward something they can
feature-detect instead.

## What changes

`GET /v1/version` gets two new fields. The existing ones are unchanged.

```json
{
  "version": "v0.104.0",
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

- `api_version` is an integer starting at 1, bumped only for changes that can
  break a working client (removing or renaming a route, field or event type,
  or changing what one means). Additions do not bump it.
- `capabilities` is a sorted, duplicate-free list of optional features.
  Each is a typed constant in `internal/proto/version.go`, so a future
  feature is one constant and one line in `proto.Capabilities()`. The initial
  names come from what exists on main today (the routes and events behind
  each are listed in the docs table).
- `docs/server/02-api.md` gets a "Versioning and capabilities" section with
  the policy and how to feature-detect, including what to do with an older
  server that leaves both fields out.
- Crush's own client only logs `server_api_version` and `client_api_version`
  next to the existing version fields when it finds a stale server. Nothing
  else changes behavior.

## Tests

- `internal/proto`: capabilities sorted and unique, the returned slice is a
  copy, JSON field names, and a response from an older server still decodes.
- `internal/server`: `GET /v1/version` over HTTP includes `api_version` and
  `capabilities`, the list is sorted and unique, and the old fields still
  carry their values.

## Open for adjustment

This is meant as a starting point, so please change whatever suits the
project better:

- the capability names (for example `host_context` and `host_theme` could be
  one name, and `sse` may be too basic to be worth listing),
- the bump policy for `api_version`,
- whether the OpenAPI `info` block should carry the same number. I left it
  alone: it says `"1.0"` today and I did not want to mix two schemes without
  agreement on it.

`golangci-lint run --new-from-rev=main ./internal/...` reports 0 issues.
