# feat(apigen): emit named component schemas with $ref

## Why

The OpenAPI document served at `/v1/docs/openapi.json` inlines every struct
into every operation and has no `components`. Third-party clients and editor
plugins that generate code from it end up with anonymous, duplicated types
(`InlineResponse200`, ...), and a few parts of the document are simply wrong:

- Error responses are described as `{"error": string}`, but the server writes
  `proto.Error`, whose field is `message`.
- `POST /v1/workspaces` reuses `proto.Workspace` as its request, so server-filled
  fields such as `id` are marked required.
- `openapi` says `3.2.1` while the code comment says 3.1.
- `info` was emitted with capitalized keys (`Title`, `Version`) because `Info`
  had no JSON tags.

## What changed

- `internal/apigen`: named structs from the root's package are emitted once
  under `components.schemas` and referenced via `$ref` (new `Schema.Ref`).
  Recursive types resolve through references. Anonymous structs stay inline.
  Name = Go type name; if two types share a name, each is prefixed with its
  package name (`ProtoSession`, `BackendSession`), independent of discovery
  order. `SchemaOf` still inlines, so the HTML docs page is unchanged in shape.
- Error body is derived from `proto.Error` through `Info.ErrorBody`, so it
  cannot drift from `jsonError`.
- `POST /v1/workspaces` now documents a dedicated `proto.CreateWorkspaceRequest`
  (`path` and `client_id` required, the rest optional). The handler decodes into
  it and converts to `proto.Workspace` for the backend.
- The base path (`/v1`) is emitted as `servers[0].url`. Paths in the document
  are relative to it, so generated clients were missing the prefix. It is a
  relative URL, valid in 3.1, and omitted when the base is empty.
- `openapi` is now `3.1.0`. Nothing in the document needs 3.2, and 3.1 is what
  codegen tools support.
- Smaller schema fixes found along the way: slices and maps of structs
  (`[]proto.Session`) were rendered as opaque objects and are now expanded;
  anonymous structs in the root package were opaque and are now expanded;
  duplicate `required` entries from shadowed embedded fields are removed.

## Behavior changes

- No wire changes. Clients still send a `proto.Workspace` body to create a
  workspace; the server just ignores the fields it never read.
- The OpenAPI document changes shape (components, `$ref`, `3.1.0`, lowercase
  `info` keys, error body). The HTML docs now also expand list element types,
  which previously showed as `proto.X` placeholders.
- Known limit: `proto.Message` has a custom `MarshalJSON`, so its component
  describes the struct fields, with `parts` as free-form.

## Testing

- New unit tests in `internal/apigen` cover `$ref` emission, name collisions
  (both discovery orders), recursion, anonymous structs, embedded structs,
  containers at the root and error-body handling.
- `internal/server` tests build the spec from the real routes and check that
  `Session`, `Message`, `Workspace` etc. exist, that every `$ref` resolves, that
  the error schema matches what `jsonError` writes, and that only `path` and
  `client_id` are required on create.
- A server test checks `servers[0].url` is `/v1` and that server URL plus each
  path matches a registered route.
- `internal/proto` tests that a `Workspace` body round-trips through
  `CreateWorkspaceRequest`.
- `go build ./...`, `go vet`, `go test ./internal/apigen/... ./internal/server/...
  ./internal/proto/...`, and golangci-lint on those packages all pass.
- Ran `openapi-typescript` against the spec from a running server: it parses
  the document and emits named types (`AgentInfo`, `Session`, `Workspace`, ...)
  under `components["schemas"]`.
