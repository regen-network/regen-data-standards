# Worked example: registry operations slice 1 (draft, not for merge)

See `../README.md` for how this relates to Auto Ontology and other semantic layers.

A first operations module for registry agent services. It imports the released claims schema 0.1.0 (`schema/versions/0.1.0/linkml.yaml`) and changes nothing in it. It stays a separate module and is **not proposed for the claims schema**. It is here so the schema owner can read the files, not to be merged as is.

## What it was built for

Registry agent services: an agent, or whoever leads a registry engagement, answering "for this engagement, where is it, what blocks the next milestone, and who acts next?" from records instead of from free-text notes in an internal operations tracker. It is not for Second Muse's outcome work.

## What the drafting session was given

- The released schema 0.1.0, its examples and the docs in this repository.
- The column names and stage list of an internal operations tracker (status columns only).
- The Registry Review MCP and Ledger MCP tools, and the NVIDIA Auto Ontology repository (read, not installed; its certified-metric pattern was borrowed).
- It was **not** given claims issues #48 or #52, or the open claims PRs for the graph store.

## Known mistake

Found in review, 21 Dec 2026: `EngagementStatusClaim` stores a review status (stage, blockers, who is awaited). Whether a finding is open is computed from its latest record and never stored, so a stored status goes stale as soon as the next evaluation arrives. The reviewer view in claims#52 already shows open findings and the conditions due at each milestone from stored records, and grouping reviews under one project is post-V1 (WP8). The files are kept as drafted so the mistake is visible; it is not to be built on.

## Files

| File | What |
|---|---|
| `registry-ops.yaml` | The module (placeholder namespace `draft.invalid`, so no IRI is minted) |
| `examples/` | Synthetic records (example.org). The `invalid` one is built to fail |
| `metrics/` | Three draft metric definitions, none run or certified |
| `CHECKS.txt` | `linkml-lint` and `linkml-validate` output, LinkML 1.11.1 |
