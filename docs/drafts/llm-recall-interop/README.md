# Claims data standards and LLM semantic layers: an interoperability draft

**Status: draft for review, not for merge.** Nothing here changes the claims schema. The example module imports released 0.1.0 and stays a separate module.

## Why this exists

Teams increasingly give LLM agents structured recall over business data through a *semantic layer*: named business terms, where each lives, how to compute a number, and whether that definition is trusted. [NVIDIA Auto Ontology](https://github.com/NVIDIA/auto-ontology) is a widely used example; dbt MetricFlow and Cube play a similar role for metrics.

Registry agent services sit next to that work. They also need agents to answer operational questions ("where is this engagement, what blocks it, who acts next?"), but their records are claims, evaluations and evidence under this repository's schema, with identity, rules and PROV provenance. The two approaches run in parallel, converge on the same questions, and are complementary: a semantic layer says what a number means and where to get it; the claims schema says who asserted what, on which evidence, and how it was judged.

This draft shows how they line up, so someone using a semantic layer can see where the claims records fit, and the reverse.

## How the pieces correspond

Auto Ontology read from its repository at commit [`a8bc7cc`](https://github.com/NVIDIA/auto-ontology/tree/a8bc7cc) (version 1.5.0). It was not installed or run.

| Semantic layer (Auto Ontology) | Claims standard (this repo) | In the example module |
|---|---|---|
| Business term | LinkML class or slot with an IRI | Reuses 0.1.0 classes (`Review`, `RegistryFindingEvaluation`, `Condition`, `Milestone` …) |
| Column mapping (term → table.column) | A binding from a term to a store and locator | `StoreBinding`, `readsStore` |
| Join between tables | A slot whose range is another class | Existing 0.1.0 slots; no new joins |
| SQL attribute (reusable calculation) | A reviewed query with stated meaning and unit | `MetricDefinition` (`metricStatement`, `sourceQuery`, `metricUnit`) |
| Certification of a term or metric | An owner certifies one exact version | `certification`, `termOwner` |
| The computed answer | A claim naming the exact definition, with its value and provenance | `MetricClaim` |
| `check_answerable` (coverage before answering) | Report which term has no binding instead of guessing | Not built; listed as a requirement |
| Served to agents over MCP | Records served by the claims engine; ledger and review data over existing MCP tools | `accessTool` on each binding |

## Where they differ

- **Stores.** Auto Ontology reads SQL databases only. Claim records are RDF / JSON-LD validated against LinkML; ledger state is read over its query API. A semantic layer reaches these only through a SQL copy.
- **Rules and provenance.** A semantic layer has terms, joins and SQL, but no class hierarchy, cardinality rules, IRIs or provenance model. Those are what the claims schema is for.
- **Data handling.** By default Auto Ontology sends schema, column names and sampled row values to a hosted model; it can be pointed at any OpenAI-compatible endpoint instead, including a local one. Plan for that before connecting sensitive stores.

## How to integrate

1. **LinkML → semantic layer (feasible, not built).** For a SQL store: a class becomes a term, a slot bound to a column becomes a column attribute, a `MetricDefinition` becomes a SQL attribute. A small one-way generator.
2. **Semantic layer → LinkML (draft input only).** Its output gives names and descriptions, not rules, ranges or identity. Treat it as a skeleton for schema review, never as schema terms.
3. **Values come back as claims.** Whatever computes a number, record it as a `MetricClaim` naming the certified definition version, so an agent can tell a checked figure from an unchecked one.
4. **Borrowed patterns:** six questions per term (meaning, location, connections, calculation, origin, trust); certification as a field; a metric is a reviewed query under a term; check answerability first; judge by lift on real questions with verified answers.

## The worked example: `registry-ops/`

A small module for the registry question above: `registry-ops.yaml`, synthetic `examples/` (one built to fail), three draft `metrics/`, and `CHECKS.txt`. It uses a placeholder namespace (`draft.invalid`), so no IRI is minted.

**Known mistake, found in review (21 Dec 2026).** `EngagementStatusClaim` *stores* a review status. Whether a finding is open is computed from its latest record and never stored, so a stored status goes stale with the next evaluation. In the semantic-layer terms above, status belongs in a `MetricDefinition` (a query over evaluations), not in a stored claim. It is kept as drafted so the mistake is visible.

## Pull it and check it

From the repository root, with LinkML 1.11.1 (the version this repo pins):

```
cd docs/drafts/llm-recall-interop/registry-ops
linkml-lint registry-ops.yaml
linkml-validate -s registry-ops.yaml -C MetricDefinition metrics/open-finding-count.yaml
linkml-validate -s registry-ops.yaml -C EngagementStatusClaim examples/EngagementStatusClaim-example-001.yaml
```

## Not checked

dbt MetricFlow and Cube are described from general knowledge, not re-read for this draft. No metric query here has been run. Auto Ontology was read, not run.
