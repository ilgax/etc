# feat(apigen): emit named component schemas with $ref

- [x] I have read [`CONTRIBUTING.md`](https://github.com/charmbracelet/.github/blob/main/CONTRIBUTING.md).
- [ ] I have created a discussion that was approved by a maintainer (for new features). <!-- tick and link once approved -->

Makes the OpenAPI document at `/v1/docs/openapi.json` usable for code generation: named types go under `components.schemas` and are referenced with `$ref`, and a few parts of the document that don't match what the server does are corrected.

## Context

The document inlines every struct into every operation and has no `components`, so clients and editor plugins that generate code from it get anonymous, duplicated types (`InlineResponse200`, ...). Some parts are also wrong:

- Error responses are described as `{"error": string}`, but the server writes `proto.Error`, whose field is `message`.
- `POST /v1/workspaces` reuses `proto.Workspace` as its request, so server-filled fields such as `id` are marked required.
- `openapi` says `3.2.1`, while the code comment says 3.1.
- `info` has capitalized keys (`Title`, `Version`) because `Info` has no JSON tags.
- Paths are relative to `/v1`, but nothing says so, so generated clients miss the prefix.

Discussed in <!-- discussion link -->.

## What changes

- `internal/apigen`: named structs from the root's package are emitted once under `components.schemas` and referenced with `$ref` (new `Schema.Ref`). Recursive types resolve through references. Anonymous structs stay inline. The name is the Go type name; when two types share a name, both get their package as a prefix (`ProtoSession`, `BackendSession`), whatever the discovery order. `SchemaOf` still inlines, so the HTML docs page keeps its shape.
- The error body is derived from `proto.Error` through `Info.ErrorBody`, so it can't drift from `jsonError`.
- `POST /v1/workspaces` documents a dedicated `proto.CreateWorkspaceRequest` (`path` and `client_id` required, the rest optional). The handler decodes into it and converts to `proto.Workspace` for the backend.
- The base path is emitted as `servers[0].url` (`/v1`), a relative URL that 3.1 allows. It's left out when the base is empty.
- `openapi` is `3.1.0`. Nothing in the document needs 3.2, and 3.1 is what code generators support.
- Smaller schema fixes: slices and maps of structs (`[]proto.Session`) were rendered as opaque objects and are now expanded; anonymous structs in the root package are expanded; duplicate `required` entries from shadowed embedded fields are removed.

## What doesn't change

- The wire format. Clients still send a `proto.Workspace` body to create a workspace; the server ignores the fields it never read.
- Routes and handlers, apart from the create request type above.
- Known limit: `proto.Message` has a custom `MarshalJSON`, so its component describes the struct fields, with `parts` free-form.

The OpenAPI document does change shape (components, `$ref`, `3.1.0`, lowercase `info` keys, the error body), and the HTML docs now expand list element types that used to show as `proto.X` placeholders.

## Testing

Run on 2026-12-07 against `origin/main` at 370a12fc:

```
go build ./...                                                          ok
go vet ./internal/apigen/ ./internal/proto/ ./internal/server/          ok
go test -race ./internal/apigen/ ./internal/proto/ ./internal/server/   ok
golangci-lint run --new-from-rev=origin/main ./...                      0 issues
```

New tests:

- `internal/apigen`: `$ref` emission, name collisions in both discovery orders, recursion, anonymous and embedded structs, containers at the root, error body.
- `internal/server`: the spec built from the real routes has `Session`, `Message`, `Workspace` and the rest; every `$ref` resolves; the error schema matches what `jsonError` writes; only `path` and `client_id` are required on create; `servers[0].url` is `/v1` and server URL plus each path matches a registered route.
- `internal/proto`: a `Workspace` body round-trips through `CreateWorkspaceRequest`.

`openapi-typescript` parses the document from a running server and emits named types (`AgentInfo`, `Session`, `Workspace`, ...) under `components["schemas"]`.

## Open questions

1. Component names: plain Go type names with a package prefix only on collisions, or always prefixed?
2. Is a dedicated `CreateWorkspaceRequest` acceptable, or should the create route keep `proto.Workspace` with the server-filled fields marked optional?
