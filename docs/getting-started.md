# Get started

You'll write a claim, validate it against the published schema, record someone's review of it, and
add a field of your own. You need Python 3.10 or later. You don't need to clone this repository.

## 1. Set up

```sh
mkdir claims-demo && cd claims-demo
python3 -m venv .venv && . .venv/bin/activate
pip install linkml==1.11.1
curl -o regen-0.1.0.yaml https://raw.githubusercontent.com/regen-network/regen-data-standards/schema-v0.1.0/schema/versions/0.1.0/linkml.yaml
```

The address names the release tag, so the file you get will never change.

## 2. Write a claim

Save this as `claim.yaml`:

```yaml
claimStatement: Our cooperative planted 400 m of native hedgerow on plot A in spring 2026.
assertedBy:
  - https://framework.regen.network/agent/01M728VMANPST7G25R4K9XP1MK
assertedAt: "2026-05-02T07:30:00+00:00"
hasSubject:
  id: https://example.org/plot/A
hasEvidenceCitation:
  - source: regen:1132H6LB5eo2x9ivXEryW2DBpgZ6qqZCtRmSC9PwvJREKbhdhXKG.pdf
```

It answers five questions: what is being said, who says it, when they said it, what it is about, and
which file backs it up. Evidence is optional. The identifiers are made up: they are names, and need not
open as web pages. [Where they come from](#where-the-identifiers-come-from) is explained below.

## 3. Validate it

```sh
linkml-validate -s regen-0.1.0.yaml -C GenericClaim claim.yaml
```

You should see `No issues found`. Now delete the `claimStatement` line and run it again:

```text
[ERROR] [claim.yaml/0] 'claimStatement' is a required property in /
```

Put the line back. Validation checks the form of a record. Whether the hedgerow is really there is a
question for a reviewer, which is the next step.

## 4. Record a review

A review is a record of its own. It names the claim and never changes it, so several people can
review the same claim and disagree. Save this as `review.yaml`:

```yaml
claimStatement: The planting log and a site visit both show 400 m of hedgerow on plot A.
assertedBy:
  - https://framework.regen.network/agent/01M728VMAR6XGR414824ZATQ18
assertedAt: "2026-06-10T09:00:00+00:00"
hasSubject:
  id: https://example.org/plot/A
hasTarget:
  - https://example.org/placeholder/claim-iri/my-claim
hasResult:
  outcome: https://example.org/vocab/review/confirmed
rationale: A steward walked the boundary and compared it with the planting log.
evaluationMethod:
  - rfs:SiteInspection
```

```sh
linkml-validate -s regen-0.1.0.yaml -C GenericEvaluation review.yaml
```

Short forms such as `rfs:` and, below, `unit:` are defined in the published schema.

`GenericEvaluation` takes any outcome you define. Use a more specific type when you can:

| To record | Use |
|---|---|
| Whether a program's requirement is met | `GenericRequirementEvaluation` |
| Whether the evidence supports the claim, and whether it is enough | `EvidenceSupportEvaluation` |
| Whether a claim's text agrees with its own fields | `ClaimConsistencyEvaluation` |
| A Regen Registry review decision or finding | `RegistryRequirementEvaluation`, `RegistryFindingEvaluation` or `RegistryReportEvaluation` |

[Evaluation and evidence](evaluation-and-evidence.md) describes each one.

## 5. Add your own fields

`GenericClaim` accepts only the shared fields, and rejects any others. When your program needs more,
such as a measured quantity, define a claim type under your own namespace. Save this as
`my-schema.yaml`:

```yaml
id: https://example.org/my-program/schema
name: my-program
prefixes:
  linkml: https://w3id.org/linkml/
  rfs: https://framework.regen.network/schema/
  my: https://example.org/my-program/schema/
imports:
  - regen-0.1.0
default_prefix: my
default_range: string
classes:
  HedgerowPlantingClaim:
    is_a: Claim
    attributes:
      plantedLength:
        range: QuantityValue
        inlined: true
        required: true
```

Add the new field to the end of `claim.yaml`:

```yaml
plantedLength:
  numericValue: 400
  hasUnit: unit:M
```

```sh
linkml-validate -s my-schema.yaml -C HedgerowPlantingClaim claim.yaml
```

Tools that know only the base Claim can still read who asserted what, about which subject, on what
evidence. [Extending the base](claim-base.md#extending-the-base-claim-type-schemas) covers the rest,
and the [C06 schema](../schema/src/C06Claim.yaml) is a full example for a soil carbon program.

## Use it in an app

In an application, validate with the JSON Schema. In JavaScript, with `npm install ajv ajv-formats`
and [`json-schema.json`](https://raw.githubusercontent.com/regen-network/regen-data-standards/schema-v0.1.0/schema/versions/0.1.0/json-schema.json)
saved next to your code:

```js
import { readFileSync } from "node:fs";
import Ajv2019 from "ajv/dist/2019.js";
import addFormats from "ajv-formats";

const schema = JSON.parse(readFileSync("json-schema.json", "utf8"));
const ajv = new Ajv2019({ strict: false, allErrors: true });
addFormats(ajv);
ajv.addSchema(schema);
const validate = ajv.getSchema(`${schema.$id}#/$defs/GenericClaim`);

const claim = {
  claimStatement: "Our cooperative planted 400 m of native hedgerow on plot A in spring 2026.",
  assertedBy: ["https://framework.regen.network/agent/01M728VMANPST7G25R4K9XP1MK"],
  assertedAt: new Date().toISOString().replace(/\.\d+Z$/, "+00:00"),
  hasSubject: { id: "https://example.org/plot/A" },
};
console.log(validate(claim) ? "valid" : validate.errors);
```

`assertedAt` must end in `+00:00` and have no fractions of a second. JavaScript writes
`….123Z` by default, which is rejected; the `replace` above fixes it.

To publish a record as linked data, add `@context` and `@type`, as every file in
[`examples/`](../schema/versions/0.1.0/examples) does. The JSON Schema checks the record without those
two keys: [how to validate each form](../schema/README.md#validating-a-document).

## Where the identifiers come from

The examples use made-up identifiers. In real use, each kind has its own source. The engine isn't
available yet, so some of them need a stand-in for now.

| Identifier | What it is | Until the engine is available |
|---|---|---|
| Agent (`assertedBy`) | `https://framework.regen.network/agent/` and a [ULID](https://github.com/ulid/spec), made once per agent and never reused | Generate a ULID for each agent in test data, and keep your own list |
| Subject (`hasSubject`) | An IRI for the plot, project or other thing the claim is about | Use a stable IRI under a domain you control |
| File (`source`) | A Regen Ledger IRI computed from the file's bytes, so a changed file gets a new one | Regen Ledger's [`ConvertHashToIRI`](https://github.com/regen-network/regen-ledger/blob/main/proto/regen/data/v2/query.proto) query turns a file's hash into its IRI |
| Claim (`hasTarget`, `reliesOn`, `wasRevisionOf`) | An IRI computed from the claim's content, so any change gives a new one | Use a placeholder you can recognise and replace, as the examples do |

## Limits in 0.1.0

Check these before you design around the schema:

- **No model for indicators, targets or payments.** A claim can be about an indicator you define
  elsewhere. The definition itself, a target, or the terms of a payment need your own schema.
- **Quantities can't be negative.** `QuantityValue` was made for sizes and areas. To state a loss or a
  decrease, define your own value type.
- **No value for a model's judgment.** `rfs:AutomatedCheck` means a check written in advance and run by
  software. For an AI model's assessment, use a method IRI of your own. Describe the exact model
  version as an agent of its own ([example](../schema/examples/agent-claim-software-version.jsonld))
  and name it in `assertedBy`. How a record should mark this is open in
  [#94](https://github.com/regen-network/regen-data-standards/issues/94).
- **No field for consent or access.** A claim can't say who may see it. Keep personal data and
  anything a community hasn't agreed to share out of claims you may publish.
- **Your own claim types are yours to maintain.** How they are versioned, found and recognized is open
  in [#106](https://github.com/regen-network/regen-data-standards/issues/106).

If one of these blocks you, or you hit another, [tell us](../CONTRIBUTING.md).
