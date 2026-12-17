# Published schema versions

Each folder here is one release of the Regen data schema, the model the Regen Claims Engine uses for
claims, evidence and evaluations. A published version never changes, so you can pin it and build
against it.

**First visit?** The [README](../../README.md) explains what this is for, and
[Get started](../../docs/getting-started.md) takes you from nothing to a validated claim.

| File | Use it to |
|---|---|
| `json-schema.json` | Validate records in an app or API. Each record type is at `#/$defs/<type>`, such as `#/$defs/GenericClaim` |
| `linkml.yaml` | Validate YAML or JSON from the command line, or extend the schema with your own types |
| `context.jsonld` | Turn a JSON record into linked data (RDF) |
| `shacl.ttl`, `hierarchy.ttl` | Validate linked data. Load them together |
| `examples/` | Copy a working record. One, `c06-mvp-claim-domain-invalid.jsonld`, is invalid on purpose |
| `records/` | Look up the evidence and activity records the examples name |

[`manifest.json`](manifest.json) lists every version with its record types (`entryPoints`), and the
SHA-256 of every file.

**Pin the release tag, not `main`:**

```text
https://raw.githubusercontent.com/regen-network/regen-data-standards/schema-v0.1.0/schema/versions/0.1.0/json-schema.json
```

The `$id` inside the JSON Schema is a name. Nothing is served at that address.

How versions are generated and checked: [schema/README.md](../README.md#published-schema-artifacts).
