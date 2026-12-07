# Feature detection for server clients

Client/server mode is experimental, and clients outside this repo (editor plugins, mobile clients) can only tell what a server supports by its exact version, so they pin one.

Proposed change, additive only: `GET /v1/version` gets two fields.

```json
"api_version": 1,
"capabilities": ["auto_approve", "background_jobs", "host_context", "host_theme",
                 "permission_mode", "pinentry", "questions", "sse", "ssh_prompts"]
```

- `api_version` is bumped only for changes that can break a working client (removing or renaming a route, field or event type, or changing its meaning). Additions don't bump it.
- `capabilities` lists optional features as typed constants in `internal/proto`, so a new feature adds one name.
- The docs get a short versioning section, including what to do with an older server that has neither field.

A tested branch is ready: https://github.com/ilgax/crush/tree/feat/api-capabilities

Questions:

1. Is this welcome, or is pinning versions the intended model while the API is experimental?
2. Capability names and granularity (`host_context` and `host_theme` could be one; `sse` may be too basic).
3. Should the OpenAPI `info.version` follow `api_version`?
