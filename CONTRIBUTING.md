# Contributing

You don't need to write a schema to help. Telling us where the model doesn't fit your work is one of
the most useful contributions.

| You want to | Do this |
|---|---|
| Ask a question, or report something unclear | [Open an issue](https://github.com/regen-network/regen-data-standards/issues/new) |
| Report that the model can't express something | Open an issue with one real or made-up statement: who says it, about what, on what evidence, and who needs to check it. [#68](https://github.com/regen-network/regen-data-standards/issues/68) has worked examples |
| Add a claim type for your own program | [Define it under your own namespace](docs/getting-started.md#5-add-your-own-fields). You don't need our approval, and publishing one doesn't mean Regen supports or endorses it. The policy is being worked out in [#106](https://github.com/regen-network/regen-data-standards/issues/106) |
| Change a shared schema | Open an issue first, then a pull request that follows [AGENTS.md](AGENTS.md) |
| Propose a taxonomy term | Follow [the term process](docs/taxonomies.md#process-for-submitting-new-terms) |
| Fix the docs | Open a pull request |

Issues and pull requests here are public. Use made-up values in examples, and leave out personal
data, partner data and anything a community hasn't agreed to share.

## Pull requests

[`AGENTS.md`](AGENTS.md) is written for people as well as coding agents. It has the checklist for
schema changes, the rules for decision records and the tags reviewers use.

A published version in `schema/versions/` never changes. A change to a definition goes in
`schema/src/` and ships in a new version ([how](schema/README.md#versions)).

## Run it locally

To check a schema change, with Python 3.10 or later:

```sh
pip install -r requirements.txt
make -C schema lint
make -C schema gen-rdf gen-hierarchy check-hierarchy check-claim-examples check-schema-artifacts
```

To run the site, with Node.js 20 and [pnpm](https://pnpm.io) 10, as in CI:

```sh
pip install -r requirements.txt
make -C schema gen-doc
pnpm install
pnpm run dev
```
