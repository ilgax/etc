# Make the server's OpenAPI document usable for code generation

The OpenAPI document at `/v1/docs/openapi.json` inlines every struct into every operation and has no `components`. Generating a client from it gives anonymous, duplicated types (`InlineResponse200`, ...). A few parts also don't match the server:

- Errors are described as `{"error": string}`; the server writes `{"message": string}` (`proto.Error`).
- `POST /v1/workspaces` reuses `proto.Workspace`, so server-filled fields such as `id` are marked required.
- `openapi` says `3.2.1` (the code comment says 3.1), `info` has capitalized keys, and nothing says paths are relative to `/v1`.

Proposed change, all in `internal/apigen` plus one request type:

- Named structs go once under `components.schemas` and are referenced with `$ref`. Names are Go type names, with a package prefix only when two types collide (`ProtoSession`, `BackendSession`).
- The error body is derived from `proto.Error`, so it can't drift.
- A `proto.CreateWorkspaceRequest` for the create route (`path` and `client_id` required). No wire change.
- `servers[0].url: /v1`, `openapi: 3.1.0`, lowercase `info` keys.

`openapi-typescript` produces named types from the result. A tested branch is ready: https://github.com/ilgax/crush/tree/feat/apigen-named-schemas

Questions:

1. Is this direction welcome for the experimental server API?
2. Collision-only prefixes, or always prefix component names?
3. A dedicated create request type, or keep `proto.Workspace` with optional server-filled fields?
