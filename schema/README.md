# Schema

[LinkML](https://linkml.io/) semantic schemas for Regen Network framework.

> **Governance scope.** These schemas govern the **registry system** — the objects the ecocredit registry issues, holds, or verifies. Non-registry operational and knowledge schemas (RegenOS, Compass, work coordination) are governed by [`regen-network/koi-gov`](https://github.com/regen-network/koi-gov), along with the cross-cutting Access, Publication, RID, and ledger-anchoring rules that apply here too. See **[`GOVERNANCE.md`](./GOVERNANCE.md)** before adding or changing a schema that references identifiers from outside this repository.

These schemas define the structure and semantics for credit class and project metadata in the Regen Network ecosystem. They provide a standardized way to describe:

- **Credit Class Information**: Metadata for carbon and biodiversity credit classes, including protocols, methodologies, eligible activities, and environment types
- **Project Information**: Geospatial and descriptive data for projects enrolled in a given credit class
- **Impact Tracking**: Primary impacts and co-benefits associated with projects
- **Taxonomies**: Controlled vocabularies for activities, environment types, and impact types

The schemas are designed to be converted to RDF/JSON-LD formats for semantic web integration and SPARQL querying.

> **Note**: Current on-chain datasets may not fully reflect this schema. The schemas in this repository (and the playground folder) represent the latest up-to-date versions of all Regen Network datasets in a format consistent with current Regen Data Standards.

## Requirements

[Install LinkML](https://linkml.io/linkml/intro/install.html) to use the helper and generator commands for interacting with LinkML schemas and data. Use the versions pinned in the repository's `requirements.txt`, which need Python 3.10 or later:

```shell
pip install -r requirements.txt
```

Every schema module needs a URI `id` (for example `https://framework.regen.network/schema/Claim`); `make lint` rejects a bare name.

## Structure

- LinkML schemas are created in `schema/src`.
- Create separate schema files for each logical schema class and `import` into the root `schemas.yaml` file.
- Generated markdown from schemas:
  ```shell
  make gen-doc
  ```
- Generate linkml enums for taxonomy terms:
  ```shell
  make gen-taxonomy
  ```

## Playground

Datasets are provided inside `schema/data/playground/{Credit-Class}/{LinkML-Class}-*.yaml` files. All datasets are managed in github as YAML files as this is more lightweight and easier to manage (as the standardized source for LinkML datasets) than storing JSON-LD or TTL files in version control.

There is a designated make task (`gen-rdf`) for validating and generating RDF data in formats besides YAML. This creates `.ttl` and `.jsonld` files for each dataset. To run the script, use the following command:

```shell
make gen-rdf
```

A Regen Ledger data module IRI, such as `regen:13toVg…rdf`, uses `regen` as its scheme. LinkML's
converter reads it as a CURIE and rejects the unknown `regen` prefix, so `gen-rdf` passes
`-P regen=regen:` to `linkml-convert`: the prefix expands to itself and the IRI is kept as written.
Pass the same option when converting such data with LinkML's tools yourself. The prefix is not
declared in the schema, because it would then become a `"regen": "regen:"` term in the generated
JSON-LD contexts, which JSON-LD processors reject as a cyclic IRI mapping. JSON-LD needs no term:
`regen:` is already an IRI scheme.

## Claim examples and checks

The base Claim is described in [`docs/claim-base.md`](../docs/claim-base.md).

| File | Shows |
|---|---|
| [`generic-claim.jsonld`](examples/generic-claim.jsonld) | A self-attested stewardship claim with an inline context. It has no credit class, impact or attestation. |
| [`generic-claim-revision.jsonld`](examples/generic-claim-revision.jsonld) | An immutable revision that names the earlier version by a labelled placeholder ClaimIRI. |
| [`generic-claim-dated.jsonld`](examples/generic-claim-dated.jsonld) | A claim from a dated project plan, whose assertion time is a date (`assertedOn`). |
| [`generic-claim-premises.jsonld`](examples/generic-claim-premises.jsonld) | A change claim that rests on two measurement claims, named by placeholder ClaimIRIs with `reliesOn`. |
| [`agent-claim.jsonld`](examples/agent-claim.jsonld) | An agent's description of itself, with a Regen Ledger account. Its subject and its one claimant are the same agent. |
| [`agent-claim-revision.jsonld`](examples/agent-claim-revision.jsonld) | The same agent moves to a new account: a new AgentClaim that names the earlier one with `wasRevisionOf`. |
| [`agent-claim-software-version.jsonld`](examples/agent-claim-software-version.jsonld) | The sensor's operator describes a version of the sensor, with `softwareVersion` and the sensor it `isVersionOf`. Its claimant is not its subject. |
| [`agent-claim.SCHEMA-INVALID-*.yaml`](examples/) | AgentClaims that must be rejected: two claimants, a revision that changes the subject, a date-only assertion time, a subject without its kind, a version without its software, software without its version, and a version of an agent that is not software. |
| [`claim.SCHEMA-INVALID-*.yaml`](examples/) | Documents the base must reject: a candidate without a claimant, a claimant inlined instead of named by rid, a claim without a statement, a language name instead of a language tag, review state, the Claim's own hash/IRI, an empty claimant set, a date-only, local-offset or `Z` assertion time, both or neither of `assertedAt` and `assertedOn`, an assertion date with a time zone, a bare-IRI subject, inlined evidence, a citation without a source, and domain fields on the base. |

A schema-invalid document fails validation against the schema; that says nothing about whether the
assertion it states is true, supported or accepted, and a schema-valid document is not thereby any of
those.

The JSON-LD files are generated from the playground fixtures in
[`data/playground/Claim/`](data/playground/Claim/), which `gen-rdf` validates, by
`make gen-claim-examples`. CI runs `make check-claim-examples`, which runs both validators the schema
generates on every document:

- JSON Schema (`linkml-validate`) over the authored YAML;
- SHACL (`gen-shacl`, run with pyshacl) over the RDF graph of the authored JSON-LD and over the
  Turtle that `gen-rdf` writes for the fixture, which `update-graph` publishes. Both are parsed
  without rdflib's literal normalization, so lexical forms are checked as written. The generated
  shapes are used unchanged.
- pyld, a JSON-LD processor that follows the JSON-LD 1.1 algorithms, over each example: it must
  give the same RDF as rdflib, which accepts some contexts conforming processors reject.
- SHACL over each example retyped as a claim type defined outside this repository, with a field of
  its own and its `rdfs:subClassOf rfs:Claim` triple. The open `Claim` shape must accept it, and
  must reject it without `assertedBy`.

The check reads that Turtle, so `gen-rdf` must run first, as it does in CI. It fails if an example
is stale, if its JSON-LD graph is not isomorphic to the fixture's published Turtle, if either
validator rejects a schema-valid example or its published Turtle, or if either accepts a
schema-invalid one. JSON Schema must reject each schema-invalid document with the error named on its first line. A document
that breaks a LinkML rule is marked `# shacl: not enforced`, and only JSON Schema must reject it
(see [Timestamps](#timestamps)).

Every agent an example names in `assertedBy` must have an `AgentClaim` in
[`data/playground/AgentClaim/`](data/playground/AgentClaim/), and so must every agent a playground record
names by rid in `assertedBy`, `wasAssociatedWith`, a ProjectInfo role slot or `hasEnvironmentalAuthority`.
In the ProjectInfo fixtures, each project's developer describes itself and the other agents its projects
name. Every `AgentClaim` that revises another
must have the `hasSubject` of the one it revises. Neither generated validator can compare two records, so
the check does: a document marked `# check: revision changes the subject` must be accepted by both
validators and rejected by this check.

The inline context is generated from `Claim.yaml` alone, with `gen-jsonld-context
--xsd-anyuri-as-iri`, so `uri` and `uriorcurie` terms (`url`, `wasRevisionOf`, `references`) map to
`@type: @id` and their values are IRI nodes, as in Turtle; without the flag they are `xsd:anyURI`
literals. Two corrections are applied because the generated JSON-LD in LinkML 1.11.1 still does not
produce the same RDF as the Turtle output.
Enum terms use `@type: @vocab` with each value mapped to its `meaning`, so an Evidence record's
`sourceType` `"TEXT"` becomes `dcmitype:Text`, not a string. Nested objects carry `@type`. The
context is not generated from `schema.yaml` because there `ProjectPost`'s `description`
(`dcterms:description`) replaces `schema:description` for every class. Both issues affect all JSON-LD generated in this repository and
are recorded for [#74](https://github.com/regen-network/regen-data-standards/issues/74) (WP1-07).

### Timestamps

`assertedAt` is written in UTC with whole seconds and the offset `+00:00`, for example
`2026-05-02T07:30:00+00:00`. RDF literals are compared by their exact text, so the same instant
written two ways (`Z` and `+00:00`, or `…:00` and `…:00.0`) would give the same assertion two
identities, and one spelling is required. XSD 1.1 names these redundancies
([lexical mappings][XSD-LEX]); its canonical representation for a zero offset is `Z`
([timezone canonical mapping][XSD-TZ]), but canonical representations "are not required for schema
processing itself" ([definition and note][XSD-CANON]). The base requires `+00:00` because LinkML and
rdflib write that form: LinkML objects rewrite `Z` as `+00:00` when they load data, and rdflib does
the same unless `NORMALIZE_LITERALS` is off. So the authored fixtures and the RDF that `gen-rdf`
publishes both conform, with no rewriting step. A tool that writes `Z` by default, such as
JavaScript's `Date.prototype.toISOString()`, must write `+00:00` instead. A pattern enforces the
format in both JSON Schema and SHACL, so `Z` is rejected
([example](examples/claim.SCHEMA-INVALID-z-suffix-assertion-time.yaml)), and so is a local offset such as
`+02:00` ([example](examples/claim.SCHEMA-INVALID-local-offset-assertion-time.yaml)). This applies to
timestamps only: date-only values elsewhere stay dates and are not shifted to UTC.

Because LinkML and rdflib would turn a rejected `Z` into an accepted `+00:00`, tools must check the
text as written. So CI validates the authored files with `linkml-validate` rather than with
`linkml-convert --validate`, and `check-claim-examples` parses RDF with literal normalization off. How
the identity recipe treats timestamp literals is decided in
[claims#1](https://github.com/regen-network/claims/issues/1).

When the source gives only a date, the assertion time is `assertedOn`, written `YYYY-MM-DD` with no
time zone, for example `2026-02-20`, rather than an invented midnight in `assertedAt`. A Claim states
exactly one of the two. That rule is a LinkML rule on `Claim`, which the generated JSON Schema
enforces and the generated SHACL does not express. The counter-examples for it
([both](examples/claim.SCHEMA-INVALID-both-assertion-times.yaml),
[neither](examples/claim.SCHEMA-INVALID-without-assertion-time.yaml)) are marked `# shacl: not enforced`:
`check-claim-examples` requires JSON Schema to reject them and reports that SHACL accepts them, so a
service that validates with SHACL alone has to check the rule itself.

[XSD-LEX]: https://www.w3.org/TR/xmlschema11-2/#rf-lexicalMappings-datetime
[XSD-CANON]: https://www.w3.org/TR/xmlschema11-2/#dt-canonical-representation
[XSD-TZ]: https://www.w3.org/TR/xmlschema11-2/#f-tzCanFragMap

## SPARQL Integration

If you are running a SPARQL endpoint, you can use the following command to push datasets via a GRAPH_STORE API to update datasets to a live SPARQL store. This adds all `.ttl` files to the graph. Override the `GRAPH_STORE_URL` env var:

```shell
export GRAPH_STORE_URL=http://localhost:7878/store
make update-graph
```
