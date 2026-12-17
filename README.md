# Regen Data Standards

Open schemas for stating what happened on the land, in a community or in a project, so that other
people and other software can check it.

This repository holds the data model for the **Regen Claims Engine**, a service now in development,
along with Regen Network's credit class, project and taxonomy standards. The current release is
[**schema 0.1.0**](schema/versions/0.1.0) (tag
[`schema-v0.1.0`](https://github.com/regen-network/regen-data-standards/tree/schema-v0.1.0)).

**New here? [Get started](docs/getting-started.md):** write a claim, validate it, and see which
records your project needs. Not a developer? This page and
[Requirements and reviews](docs/requirements.md) need no setup, and you can
[describe your case in an issue](CONTRIBUTING.md) without writing any schema.

## Why it exists

Programs that fund, certify or report ecological and social outcomes rest on statements such as "we
planted 400 m of hedgerow". Those statements usually sit in PDFs, spreadsheets and separate apps. It
is hard to tell who said what, on what evidence, who checked it, and whether it has changed since.

The schema gives each statement, and each judgment about it, one shared form that software can check.
A record made in one tool can then be read, reviewed and reused in another.

A record that passes validation is well formed. That doesn't make it true, supported or accepted.

## How it fits together

```mermaid
flowchart LR
    AG[Agent] -- asserts --> C[Claim]
    C -- cites --> F[Evidence file]
    R[Reviewer or software] -- issues --> EV[Evaluation]
    EV -- assesses --> C
    EV -- applies --> RQ[Requirement]
```

| Record | What it says | Example |
|---|---|---|
| **Claim** | One assertion about one subject, made by someone at a stated time | [generic-claim](schema/examples/generic-claim.jsonld) |
| **Evidence** | What a cited file is, its hash and where to fetch it | [evidence](schema/examples/evidence.jsonld) |
| **Agent claim** | Who a person, organization, community or piece of software is | [agent-claim](schema/examples/agent-claim.jsonld) |
| **Evaluation** | A dated judgment by a reviewer or by software. It is a claim too, so it has an author and can be evaluated | [generic-evaluation](schema/examples/generic-evaluation.jsonld) |
| **Requirement**, **requirement set** | What a program asks for, as exact versions | [requirement-set](schema/examples/requirement-set.jsonld) |
| **Claim set** | A fixed list of exact claim versions, such as one submission | [claim-set](schema/examples/claim-set.jsonld) |

Records don't change once made. A correction is a new version that names the one it revises.

## Find your starting point

| You are | Records you'll use most | Read |
|---|---|---|
| Building an app that records field work or community review | Claim, Evidence, GenericEvaluation | [Get started](docs/getting-started.md), then [the base Claim](docs/claim-base.md) |
| Designing an outcomes program, or paying for results | Requirement, RequirementSet, your own claim types | [Requirements and reviews](docs/requirements.md), [Add your own fields](docs/getting-started.md#5-add-your-own-fields) |
| Building automated or AI-assisted checks | Agent claim with a software version, GenericRequirementEvaluation, EvidenceSupportEvaluation | [Evaluation and evidence](docs/evaluation-and-evidence.md), [Limits in 0.1.0](docs/getting-started.md#limits-in-010) |
| Defining indicators or a measurement framework | Your own claim types on the base Claim | [Extending the base](docs/claim-base.md#extending-the-base-claim-type-schemas) |
| A registry, verifier or auditor | RegistryRequirementEvaluation, RegistryFindingEvaluation, ClaimSet | [Evaluation and evidence](docs/evaluation-and-evidence.md), [Claim sets](docs/claim-sets.md) |
| Describing credit classes or projects | CreditClassInfo, ProjectInfo, taxonomies | [Schema reference](schema/README.md), [Taxonomies](docs/taxonomies.md) |

## What you can use today

| Part | Status |
|---|---|
| Schema 0.1.0: JSON Schema, JSON-LD context, SHACL shapes, merged LinkML and examples | **Released.** A published version never changes, so you can pin it. [What each file is for](schema/versions/README.md) |
| Outcome targets, payment terms, consent, and marking an AI model's judgment | **Not in 0.1.0.** [All limits](docs/getting-started.md#limits-in-010) |
| Credit class and project schemas, taxonomies | Maintained here. On-chain datasets may not fully match them yet |
| Claims Engine, the service that will store, identify, evaluate and publish claims | **In development.** There is no hosted service or public API to call yet |
| Mappings to other formats, such as Hypercerts | Not published. Discussion: [#97](https://github.com/regen-network/regen-data-standards/issues/97) |

The engine is built in a separate repository, `regen-network/claims`, which is private for now. The
reference docs link to its decisions and issues, and **those links return a 404 unless you have
access**. Labels such as `WP1-06` are the engine team's work packages; you can ignore them. If a
private link hides something you need, [open an issue](https://github.com/regen-network/regen-data-standards/issues/new)
and we'll explain it here.

## Repository map

| Path | Contents |
|---|---|
| [`docs/`](docs) | Guides and reference for the claims model, and [decision records](docs/adr/README.md) |
| [`schema/versions/`](schema/versions) | Published, immutable releases. **Build against these** |
| [`schema/src/`](schema/src) | LinkML source for the next release |
| [`schema/examples/`](schema/examples) | Valid records, and invalid ones that show what is rejected |
| [`schema/data/playground/`](schema/data/playground) | Credit class and project datasets, and the source of the examples |
| [`src/`](src) | The [framework.regen.network](https://framework.regen.network) site and the taxonomy terms |

## Questions and contributions

Regen Network Development, PBC maintains this repository with outside contributors. Ask a question or
report a gap in an [issue](https://github.com/regen-network/regen-data-standards/issues). To propose a
change, see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[Apache License 2.0](LICENSE). Copyright 2026 Regen Network Development, PBC. The license covers this
repository. The engine is a separate repository and isn't covered by it.
