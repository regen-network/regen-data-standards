#!/usr/bin/env python3
"""Generate and check the Claim, Evaluation, Requirement and C06 claim JSON-LD examples.

    python3 scripts/claim-examples.py generate   # rewrite examples/*.jsonld, without checking
    python3 scripts/claim-examples.py check      # fail if anything is stale or wrong

generate only writes the examples, so it runs on a clean checkout. check also
reads the Turtle that gen-rdf and gen-hierarchy write, so run those first.

Run from the schema/ directory. Each example is built from a playground
fixture (validated by gen-rdf in CI) plus an inline JSON-LD context generated
from the module that defines the example's class (src/Claim.yaml for Claim,
src/C06Claim.yaml for the C06 classes, and so on) with --xsd-anyuri-as-iri, so that uri- and
uriorcurie-valued terms, such as wasRevisionOf, map to "@type": "@id" (an IRI
node, as in the Turtle output) instead of an xsd:anyURI literal. Two
corrections are applied to the generated context, because this LinkML
version's JSON-LD output does not produce the same RDF as its Turtle output:

- enum-valued terms get "@type": "@vocab" and a scoped context mapping each
  permissible value to its `meaning`, so "TEXT" expands to dcmitype:Text
  instead of a string literal. A slot whose range a class narrows to an enum
  (slot_usage) is mapped the same way. Where the generated context gives that
  class a type-scoped term instead, such as outcome on each EvaluationResult
  type, the type-scoped term is mapped to the class's own enum, and a
  type-scoped uriorcurie term gets "@type": "@id";
- nested inlined objects get an explicit "@type", as in the Turtle output. A
  selector's "@type" is the class its selectorType names (oa:FragmentSelector
  or oa:TextQuoteSelector), which then replaces selectorType.

The check validates every document with both validators the schema generates:

- JSON Schema (linkml-validate) over the authored YAML;
- SHACL (gen-shacl, closed shapes) over the RDF graph of the authored JSON-LD
  and over the Turtle that gen-rdf publishes for the fixture, both parsed
  without rdflib's literal normalization so that lexical forms are checked as
  written (rdflib would otherwise rewrite a Z in assertedAt, which the
  pattern rejects, as +00:00). The generated shapes are used unchanged.
  Claims and evaluations cite files by their Raw IRI, which names no record,
  so they conform on their own; they are still checked merged with the
  records, as the graph store holds them. Evidence records reference Activity
  records by IRI (wasGeneratedBy), and a revision references an earlier
  Evidence record (wasRevisionOf); the shapes require each to be an
  rfs:Activity or an rfs:Evidence. So each document is checked together with
  the Turtle gen-rdf wrote for the records it can reference: a claim or
  evaluation with the Evidence and Activity records, an Evidence record with
  the Activity records and the other Evidence records, excluding its own
  stored copy, since merged with itself its digest (a blank node) would be
  duplicated. An AgentClaim is merged with nothing: the agents it names, such
  as the software in isVersionOf, are named by rid, which the shapes do not
  check against a record.
  Activity records are typed with a kind of Activity (GenericActivity,
  Capture, Review), so they are merged together with the class hierarchy
  gen-hierarchy publishes, which the store holds too. An evaluation names the
  Review it was made in (wasGeneratedBy), and a requirement cites its source
  document's file, which an Evidence record describes, so both are checked
  with these records too.
  An Activity correction can reference an earlier Activity with replaces, so
  it is checked with the other Activity records, excluding its own stored
  copy, found by its Activity IRI.

Each example must be current, its JSON-LD graph isomorphic to the fixture's
published Turtle (run make gen-rdf first), and accepted by both validators. Each
example is also converted to RDF with pyld, a JSON-LD processor that follows the
JSON-LD 1.1 algorithms, and must give the same graph as rdflib: rdflib's parser
accepts some contexts that conforming processors reject, such as a cyclic IRI
mapping. The class of a fixture is the part of its file name before the first
"-", as in gen-rdf. Every schema-invalid examples/*.SCHEMA-INVALID-*.yaml document must
be rejected by both validators: by JSON
Schema with the error named on its first line ("# expect: ..."), and by SHACL.
Its class is named on a "# class: ..." line, and is Claim when there is none.
A document that breaks a LinkML rule carries a "# shacl: not enforced" line:
the generated SHACL does not express rules, so only JSON Schema must reject it,
and the check reports that SHACL accepts it. The line may give another reason
in parentheses. A document marked "# graph: with the Evidence records" is valid
on its own ("# expect: accepted alone"), and SHACL must reject it merged with
the Evidence records, as the graph store merges it.

For each example with citations, a claim's hasEvidenceCitation or a
requirement's requirementSource, the check also changes a selector and requires
that the cited file IRIs and the Evidence records that describe them (their
sourceFile) stay the same, while the citing document's graph changes.

Every record names its agents by rid (assertedBy, wasAssociatedWith, the
ProjectInfo role slots), and each agent is described in AgentClaims. The check
loads the AgentClaims gen-rdf wrote: every agent an example names in
assertedBy must have one, and so must every agent any playground record names
in one of AGENT_SLOTS. Every AgentClaim that revises
another (wasRevisionOf) must describe the same agent (hasSubject) as the
AgentClaim it revises, which it names by a placeholder ClaimIRI listed in
AGENT_CLAIM_IRIS. Every agent an AgentClaim names in isVersionOf must have an
AgentClaim that describes it with agentKind SOFTWARE_AGENT (prov:SoftwareAgent).
Neither generated validator can compare two records, so a schema-invalid
example marked "# check: revision changes the subject" or "# check:
isVersionOf names no software agent" must be accepted by both and rejected by
this check.

The generic examples are GenericClaims, GenericEvaluations,
GenericRequirementEvaluations and GenericRequirements, whose shapes are closed.
The base Claim, Evaluation, RequirementEvaluation and Requirement are abstract,
so their shapes are open: they check the base content of every claim type, kind
of evaluation or kind of requirement and let it add fields. To check that, each generic example is also retyped as a class defined
outside this schema, with a field of its own and the rdfs:subClassOf triple that
such a schema publishes with its data. The open base shape must accept it, and
must reject it without a field the base requires (assertedBy for a Claim or an
Evaluation, appliesRequirement for a RequirementEvaluation, requirementStatement
for a Requirement).

Every other example (a claim type or a kind of evaluation) is also checked as
the graph store holds it, with the class hierarchy gen-hierarchy publishes, so
the open base shapes apply to it as well as its own closed shape. It must
conform, so the fields it inherits are accepted, and with an undeclared field it
must be rejected by its own shape only, not by a base shape. Run gen-hierarchy
first.
Each example's JSON-LD graph must also be isomorphic to the Turtle that gen-rdf
publishes for its fixture (run make gen-rdf first), and both are checked with
SHACL, parsed without rdflib's literal normalization.
"""

import glob
import json
import logging
import subprocess
import sys
from pathlib import Path

import rdflib
import yaml
from pyld import jsonld as pyld
from pyshacl import validate as shacl_validate
from rdflib.compare import isomorphic
from rdflib.namespace import RDF, RDFS, SH
from linkml_runtime.utils.schemaview import SchemaView

SCHEMA = "src/schema.yaml"
# The module that defines each class: its JSON-LD context and SHACL shapes are
# generated from that module and its imports.
MODULES = {
    "GenericClaim": "src/Claim.yaml",
    "Evidence": "src/Evidence.yaml",
    "GenericActivity": "src/Activity.yaml",
    "Capture": "src/Activity.yaml",
    "GenericEvaluation": "src/Evaluation.yaml",
    "GenericRequirementEvaluation": "src/Evaluation.yaml",
    "EvidenceSupportEvaluation": "src/Evaluation.yaml",
    "ClaimConsistencyEvaluation": "src/Evaluation.yaml",
    "RegistryReviewEvaluation": "src/RegistryReviewEvaluation.yaml",
    "RegistryRequirementEvaluation": "src/RegistryReviewEvaluation.yaml",
    "RegistryFindingEvaluation": "src/RegistryReviewEvaluation.yaml",
    "RegistryReportEvaluation": "src/RegistryReviewEvaluation.yaml",
    "C06ProjectClaim": "src/C06Claim.yaml",
    "C06CohortClaim": "src/C06Claim.yaml",
    "C06SiteClaim": "src/C06Claim.yaml",
    "C06PlotClaim": "src/C06Claim.yaml",
    "AgentClaim": "src/AgentClaim.yaml",
    "GenericRequirement": "src/Requirement.yaml",
    "RequirementSet": "src/Requirement.yaml",
    "Review": "src/Requirement.yaml",
    "ClaimSet": "src/ClaimSet.yaml",
    "ClaimSetCompletenessClaim": "src/ClaimSet.yaml",
}
EXAMPLES = {
    "data/playground/Claim/GenericClaim-001.yaml": "examples/generic-claim.jsonld",
    "data/playground/Claim/GenericClaim-002-revision.yaml": "examples/generic-claim-revision.jsonld",
    "data/playground/Claim/GenericClaim-003-dated.yaml": "examples/generic-claim-dated.jsonld",
    "data/playground/Claim/GenericClaim-004-premises.yaml": "examples/generic-claim-premises.jsonld",
    "data/playground/Claim/GenericClaim-007-speakers.yaml": "examples/generic-claim-speakers.jsonld",
    "data/playground/Claim/GenericClaim-005-participants.yaml": "examples/generic-claim-participants.jsonld",
    "data/playground/Claim/GenericClaim-006-meeting-statement.yaml": "examples/generic-claim-meeting-statement.jsonld",
    "data/playground/C06SiteClaim/C06SiteClaim-mvp-001.yaml": "examples/c06-mvp-claim.jsonld",
    "data/playground/RegistryRequirementEvaluation/RegistryRequirementEvaluation-crediting-term-001.yaml": "examples/registry-requirement-evaluation.jsonld",
    "data/playground/RegistryFindingEvaluation/RegistryFindingEvaluation-cl-001.yaml": "examples/registry-finding-evaluation.jsonld",
    "data/playground/RegistryReportEvaluation/RegistryReportEvaluation-validation-001.yaml": "examples/registry-report-evaluation.jsonld",
    "data/playground/Evaluation/GenericEvaluation-001.yaml": "examples/generic-evaluation.jsonld",
    "data/playground/GenericRequirementEvaluation/GenericRequirementEvaluation-crediting-term-001.yaml": "examples/generic-requirement-evaluation.jsonld",
    "data/playground/Evidence/Evidence-field-records-S-001-2019-2021.yaml": "examples/evidence.jsonld",
    "data/playground/Evidence/Evidence-meeting-0042-transcript-v1.yaml": "examples/evidence-capture.jsonld",
    "data/playground/Evidence/Evidence-planting-log-2026-v1-revision.yaml": "examples/evidence-revision.jsonld",
    "data/playground/GenericActivity/GenericActivity-field-operations-S-001-2019-2021.yaml": "examples/generic-activity.jsonld",
    "data/playground/Capture/Capture-meeting-0042-transcript-2026-05-02.yaml": "examples/capture.jsonld",
    "data/playground/Capture/Capture-meeting-0042-transcript-correction.yaml": "examples/capture-correction.jsonld",
    "data/playground/Capture/Capture-meeting-0042-transcript-correction-again.yaml": "examples/capture-correction-again.jsonld",
    "data/playground/Capture/Capture-meeting-0042-transcript-2026-05-03.yaml": "examples/capture-refetch.jsonld",
    "data/playground/GenericActivity/GenericActivity-field-operations-S-001-correction.yaml": "examples/generic-activity-correction.jsonld",
    "data/playground/EvidenceSupportEvaluation/EvidenceSupportEvaluation-generic-001.yaml": "examples/evidence-support-evaluation.jsonld",
    "data/playground/ClaimConsistencyEvaluation/ClaimConsistencyEvaluation-generic-001.yaml": "examples/claim-consistency-evaluation.jsonld",
    "data/playground/C06ProjectClaim/C06ProjectClaim-mvp-001.yaml": "examples/c06-project-claim.jsonld",
    "data/playground/C06CohortClaim/C06CohortClaim-mvp-001.yaml": "examples/c06-cohort-claim.jsonld",
    "data/playground/C06PlotClaim/C06PlotClaim-mvp-001.yaml": "examples/c06-plot-claim.jsonld",
    "data/playground/C06ProjectClaim/C06ProjectClaim-statement-001.yaml": "examples/c06-project-claim-statement.jsonld",
    "data/playground/AgentClaim/AgentClaim-hedgerow-cooperative.yaml": "examples/agent-claim.jsonld",
    "data/playground/AgentClaim/AgentClaim-hedgerow-cooperative-revision.yaml": "examples/agent-claim-revision.jsonld",
    "data/playground/AgentClaim/AgentClaim-meeting-sensor-1.4.2.yaml": "examples/agent-claim-software-version.jsonld",
    "data/playground/GenericRequirement/GenericRequirement-example-crediting-period.yaml": "examples/generic-requirement.jsonld",
    "data/playground/RequirementSet/RequirementSet-example-registration-2025-11.yaml": "examples/requirement-set.jsonld",
    "data/playground/Review/Review-P-001-registration.yaml": "examples/review.jsonld",
    "data/playground/ClaimSet/ClaimSet-p-001-registration-package.yaml": "examples/claim-set.jsonld",
    "data/playground/ClaimSetCompletenessClaim/ClaimSetCompletenessClaim-p-001-registration.yaml": "examples/claim-set-completeness-claim.jsonld",
}
INVALID_GLOB = "examples/*.SCHEMA-INVALID-*.yaml"
# The records documents reference by IRI, as the graph store holds them.
RECORD_GLOBS = {
    "evidence": ["data/playground/Evidence/*.ttl"],
    "activity": [
        "data/playground/GenericActivity/*.ttl",
        "data/playground/Capture/*.ttl",
        "data/playground/Review/*.ttl",
    ],
    "agent_claim": ["data/playground/AgentClaim/*.ttl"],
}
# The AgentClaim each placeholder ClaimIRI stands for (regen-network/claims#1).
AGENT_CLAIM_IRIS = {
    "https://example.org/placeholder/claim-iri/agent-claim-hedgerow-cooperative-v1":
        "data/playground/AgentClaim/AgentClaim-hedgerow-cooperative.ttl",
}
RFS = "https://framework.regen.network/schema/"
AGENT_CLAIM = rdflib.URIRef(RFS + "AgentClaim")
ASSERTED_BY = rdflib.URIRef(RFS + "assertedBy")
HAS_SUBJECT = rdflib.URIRef(RFS + "hasSubject")
WAS_REVISION_OF = rdflib.URIRef("http://www.w3.org/ns/prov#wasRevisionOf")
IS_VERSION_OF = rdflib.URIRef("http://purl.org/dc/terms/isVersionOf")
AGENT_KIND = rdflib.URIRef(RFS + "agentKind")
SOFTWARE_AGENT = rdflib.URIRef("http://www.w3.org/ns/prov#SoftwareAgent")
REVISION_MARK = "# check: revision changes the subject"
VERSION_MARK = "# check: isVersionOf names no software agent"
# The slots that name an agent by rid.
AGENT_SLOTS = ["assertedBy", "wasAssociatedWith", "hasProjectDeveloper", "hasProjectMonitor",
               "hasProjectOperator", "hasProjectOwner", "hasProjectPartner", "hasProjectVerifier",
               "hasEnvironmentalAuthority"]
ACTIVITY_CLASSES = {"GenericActivity", "Capture", "Review"}
ACTIVITY_TYPES = {rdflib.URIRef(RFS + name) for name in ACTIVITY_CLASSES}
EVIDENCE_TYPE = rdflib.URIRef("https://framework.regen.network/schema/Evidence")
GRAPH_MARK = "# graph: with the Evidence records"
HIERARCHY = "data/playground/vocabulary/hierarchy.ttl"
# The abstract base each generic class stands for, whose shape is open, and a
# field that base requires.
OPEN_BASES = {
    "GenericClaim": ("Claim", "assertedBy"),
    "GenericEvaluation": ("Evaluation", "assertedBy"),
    "GenericRequirementEvaluation": ("RequirementEvaluation", "appliesRequirement"),
    "GenericRequirement": ("Requirement", "requirementStatement"),
}
EXTENSION_FIELD = rdflib.URIRef("https://example.org/schema/extensionField")
UNDECLARED_FIELD = rdflib.URIRef("https://example.org/schema/undeclaredField")

# Ill-typed literals in the schema-invalid examples are expected; they are reported
# by the validators, not as parser warnings.
logging.getLogger("rdflib.term").setLevel(logging.ERROR)


def run(*args):
    return subprocess.run(args, capture_output=True, text=True)


def enum_ranges(view, scoped=()):
    """Yield (slot name, enum) for every slot whose range is an enum, including
    a range a class narrows with slot_usage, unless the context scopes that
    slot to the class."""
    for slot in view.all_slots().values():
        if slot.range and view.get_enum(slot.range):
            yield slot.name, view.get_enum(slot.range)
    for class_name in view.all_classes():
        for slot in view.class_induced_slots(class_name):
            if (class_name, slot.name) in scoped:
                continue
            if slot.range and view.get_enum(slot.range):
                yield slot.name, view.get_enum(slot.range)


def enum_term(term, enum):
    return {
        "@id": term["@id"] if isinstance(term, dict) else term,
        "@type": "@vocab",
        "@context": {
            text: pv.meaning for text, pv in enum.permissible_values.items()
        },
    }


def type_scoped(view, context):
    """Yield (class name, slot) for every term the context scopes to a class."""
    for class_name in view.all_classes():
        term = context.get(class_name)
        if isinstance(term, dict) and isinstance(term.get("@context"), dict):
            for slot in view.class_induced_slots(class_name):
                if slot.name in term["@context"]:
                    yield class_name, slot


def inline_context(view, source):
    result = run("gen-jsonld-context", "--xsd-anyuri-as-iri", source)
    if result.returncode != 0:
        sys.exit(result.stderr)
    context = json.loads(result.stdout)["@context"]
    scoped = list(type_scoped(view, context))
    for name, enum in enum_ranges(view, {(c, slot.name) for c, slot in scoped}):
        if name in context:
            context[name] = enum_term(context[name], enum)
    for class_name, slot in scoped:
        terms = context[class_name]["@context"]
        if view.get_enum(slot.range):
            terms[slot.name] = enum_term(terms[slot.name], view.get_enum(slot.range))
        elif slot.range in ("uri", "uriorcurie"):
            terms[slot.name] = {**terms[slot.name], "@type": "@id"}
    return context


def shacl_shapes(source):
    result = run("gen-shacl", source)
    if result.returncode != 0:
        sys.exit(result.stderr)
    return rdflib.Graph().parse(data=result.stdout, format="turtle")


def designated_class(view, class_name, data):
    """Return the subclass a type designator (such as selectorType) names."""
    for slot in view.class_induced_slots(class_name):
        if slot.designates_type and slot.name in data:
            for name in view.class_descendants(class_name):
                if view.get_uri(view.get_class(name)) == data[slot.name]:
                    return name, slot.name
    return class_name, None


def typed(view, class_name, data):
    """Return data with "@type" on this object and on nested inlined objects."""
    class_name, designator = designated_class(view, class_name, data)
    out = {"@type": class_name}
    for key, value in data.items():
        if key == designator:
            continue  # stated by "@type"
        try:
            slot = view.induced_slot(key, class_name)
        except ValueError:
            slot = None  # not in the schema: kept, so validation can reject it
        if slot is not None and slot.range in view.all_classes() and slot.inlined:
            # Non-objects (such as a bare IRI) are kept as written, so
            # validation can reject them.
            if isinstance(value, list):
                value = [typed(view, slot.range, v) if isinstance(v, dict) else v for v in value]
            elif isinstance(value, dict):
                value = typed(view, slot.range, value)
        out[key] = value
    return out


def build(module, class_name, source, data=None):
    if data is None:
        data = yaml.safe_load(Path(source).read_text())
    document = {"@context": module["context"], **typed(module["view"], class_name, data)}
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def lexical_graph(text, format):
    """Parse RDF keeping lexical forms as written (a Z stays Z, not +00:00)."""
    rdflib.NORMALIZE_LITERALS = False
    try:
        return rdflib.Graph().parse(data=text, format=format)
    finally:
        rdflib.NORMALIZE_LITERALS = True


def published_turtle(fixture):
    """Return the Turtle gen-rdf wrote for a fixture, which update-graph publishes."""
    path = Path(fixture).with_suffix(".ttl")
    if not path.exists():
        sys.exit(f"{path} is missing: run make gen-rdf")
    return path


def json_schema_check(document, class_name):
    """Validate an authored YAML document with JSON Schema (linkml-validate)."""
    result = run("linkml-validate", "-s", SCHEMA, "-C", class_name, document)
    return result.returncode == 0, result.stdout + result.stderr


def class_uri(view, name):
    return rdflib.URIRef(view.get_uri(view.get_element(name), expand=True))


def as_extension(view, graph, class_name, without=None):
    """Retype the record as a class defined outside this schema, with a field of its own."""
    uri = lambda name: class_uri(view, name)
    base, _ = OPEN_BASES[class_name]
    extension = rdflib.URIRef(f"https://example.org/schema/Extension{base}")
    out = rdflib.Graph()
    for triple in graph:
        out.add(triple)
    root = next(out.subjects(RDF.type, uri(class_name)))
    out.remove((root, RDF.type, uri(class_name)))
    out.add((root, RDF.type, extension))
    out.add((extension, RDFS.subClassOf, uri(base)))
    out.add((root, EXTENSION_FIELD, rdflib.Literal("claim-type content")))
    if without:
        out.remove((root, uri(without), None))
    return out


def record_store():
    """The Evidence, Activity and AgentClaim records as the graph store holds them: gen-rdf's Turtle."""
    store = {}
    for kind, patterns in RECORD_GLOBS.items():
        paths = sorted(path for pattern in patterns for path in glob.glob(pattern))
        if not paths:
            sys.exit(f"No {kind} record Turtle found: run make gen-rdf")
        store[kind] = rdflib.Graph()
        store[kind + "_records"] = []
        store[kind + "_paths"] = paths
        for path in paths:
            record = lexical_graph(Path(path).read_text(), "turtle")
            store[kind + "_records"].append(record)
            store[kind] += record
    # An activity record's type is a kind of Activity: sh:class rfs:Activity
    # holds for it only with the class hierarchy.
    store["activity"] += hierarchy()
    return store


def with_store(graph, store, class_name=None):
    """Return graph merged with the records a document of class_name can reference.

    An Activity correction references an earlier Activity, so it is merged
    with the other Activity records except its own stored copy, found by the
    document's Activity IRI. Matching any IRI it holds would also leave out
    the records it replaces: the agents it names are IRIs (their rids), and
    other Activity records name the same agents. An Evidence record
    references Activity records, and a revision an earlier Evidence record, so
    it is merged with the other Evidence records except its own stored copy,
    found by its Evidence IRI: merged with itself, its digest (a blank node)
    would be duplicated. Other documents are merged with the Activity and
    Evidence records, except an AgentClaim, which is merged with nothing:
    the agents it names are rids, which its shape does not check against a
    record."""
    merged = rdflib.Graph()
    merged += graph
    if class_name == "AgentClaim":
        pass
    elif class_name in ACTIVITY_CLASSES:
        merged += hierarchy()
        own_iris = {s for s, kind in graph.subject_objects(RDF.type) if kind in ACTIVITY_TYPES}
        for record in store["activity_records"]:
            if not own_iris.intersection(record.subjects()):
                merged += record
    else:
        merged += store["activity"]
        if class_name == "Evidence":
            own_iris = set(graph.subjects(RDF.type, EVIDENCE_TYPE))
            for record in store["evidence_records"]:
                if not own_iris.intersection(record.subjects()):
                    merged += record
        else:
            merged += store["evidence"]
    return merged


def agents_named_in_records(view):
    """For each agent the playground records name in AGENT_SLOTS, the records that name it."""
    slots = {rdflib.URIRef(view.get_uri(view.all_slots()[name], expand=True)) for name in AGENT_SLOTS}
    named = {}
    for path in sorted(glob.glob("data/playground/*/*.ttl")):
        graph = rdflib.Graph().parse(path, format="turtle")
        for slot in slots:
            for agent in graph.objects(None, slot):
                named.setdefault(agent, []).append(path)
    return named


def described_agents(store):
    """The agents the AgentClaims describe: their hasSubject rids."""
    return {o for record in store["agent_claim_records"] for o in record.objects(None, HAS_SUBJECT)}


def agent_kinds(store):
    """For each agent the AgentClaims describe, the kinds (agentKind) they give it."""
    kinds = {}
    for record in store["agent_claim_records"]:
        for agent in record.objects(None, HAS_SUBJECT):
            kinds.setdefault(agent, set()).update(record.objects(agent, AGENT_KIND))
    return kinds


def version_problems(graph, store):
    """For each agent graph names in isVersionOf, why no AgentClaim describes it as a software agent."""
    kinds = agent_kinds(store)
    problems = []
    for software in sorted(set(graph.objects(None, IS_VERSION_OF)), key=str):
        if software not in kinds:
            problems.append(f"no AgentClaim describes {software}")
        elif kinds[software] != {SOFTWARE_AGENT}:
            problems.append(f"the AgentClaims describe {software} as {sorted(map(str, kinds[software]))},"
                            f" not {SOFTWARE_AGENT}")
    return problems


def revisions(graph):
    """The AgentClaims in graph that revise another, with the ClaimIRI each names."""
    return [(claim, revised) for claim in graph.subjects(RDF.type, AGENT_CLAIM)
            for revised in graph.objects(claim, WAS_REVISION_OF)]


def revision_problems(graph, store):
    """For each AgentClaim in graph that revises another, how its subject differs
    from the subject of the AgentClaim it revises."""
    problems = []
    for claim, revised in revisions(graph):
        path = AGENT_CLAIM_IRIS.get(str(revised))
        if path not in store["agent_claim_paths"]:
            problems.append(f"revises {revised}, which names no AgentClaim in AGENT_CLAIM_IRIS")
            continue
        earlier = store["agent_claim_records"][store["agent_claim_paths"].index(path)]
        subjects = set(graph.objects(claim, HAS_SUBJECT))
        earlier_subjects = set(earlier.objects(None, HAS_SUBJECT))
        if subjects != earlier_subjects:
            problems.append(f"subject {sorted(map(str, subjects))}, revised AgentClaim's subject"
                            f" {sorted(map(str, earlier_subjects))}")
    return problems


def citations(data):
    """Return the citations of a record: a claim's evidence, a requirement's source."""
    return data.get("hasEvidenceCitation", []) + ([data["requirementSource"]] if "requirementSource" in data else [])


def change_selector(data):
    """Return a copy of data whose first citation with a selector has that selector changed."""
    data = json.loads(json.dumps(data))
    citation = next(c for c in citations(data) if c.get("selector"))
    selector = citation["selector"][0]
    key = "value" if "value" in selector else "exact"
    selector[key] = selector[key] + "-changed"
    return data


def hierarchy():
    if not Path(HIERARCHY).exists():
        sys.exit(f"{HIERARCHY} is missing: run make gen-hierarchy")
    return rdflib.Graph().parse(HIERARCHY, format="turtle")


def with_undeclared_field(view, graph, class_name):
    out = rdflib.Graph()
    out += graph
    root = next(out.subjects(RDF.type, class_uri(view, class_name)))
    out.add((root, UNDECLARED_FIELD, rdflib.Literal("undeclared")))
    return out


def rejecting_shapes(graph, shapes):
    _, results, _ = shacl_validate(graph, shacl_graph=shapes)
    return {results.value(r, SH.sourceShape) for r in results.subjects(RDF.type, SH.ValidationResult)}


def shacl_report(graph, shapes):
    conforms, results, _ = shacl_validate(graph, shacl_graph=shapes)
    messages = [str(m) for m in results.objects(None, SH.resultMessage)]
    return conforms, messages


def fixture_class(fixture):
    return Path(fixture).name.split("-", 1)[0]


def invalid_class(text):
    for line in text.splitlines():
        if line.startswith("# class:"):
            return line.removeprefix("# class:").strip()
    return "GenericClaim"


def main(mode):
    modules = {}

    def module_for(class_name):
        source = MODULES[class_name]
        if source not in modules:
            view = SchemaView(source)
            modules[source] = {
                "view": view,
                "context": inline_context(view, source),
                "shapes": shacl_shapes(source),
            }
        return modules[source]

    if mode == "generate":
        for fixture, example in EXAMPLES.items():
            class_name = fixture_class(fixture)
            Path(example).write_text(build(module_for(class_name), class_name, fixture))
            print(f"✅ wrote {example}")
        return

    failures = 0
    store = record_store()
    classes = hierarchy()

    for fixture, example in EXAMPLES.items():
        class_name = fixture_class(fixture)
        module = module_for(class_name)
        text = build(module, class_name, fixture)
        if not Path(example).exists() or Path(example).read_text() != text:
            print(f"❌ {example} is stale: run make gen-claim-examples")
            failures += 1
            continue
        try:
            nquads = pyld.to_rdf(json.loads(text), {"format": "application/n-quads"})
            if isomorphic(rdflib.Graph().parse(data=nquads, format="nquads"),
                          rdflib.Graph().parse(data=text, format="json-ld")):
                print(f"✅ {example}: pyld gives the same RDF as rdflib")
            else:
                print(f"❌ {example}: pyld and rdflib give different RDF")
                failures += 1
        except pyld.JsonLdError as error:
            print(f"❌ {example}: pyld rejects it ({error.type}: {error})")
            failures += 1
        valid, output = json_schema_check(fixture, class_name)
        if valid:
            print(f"✅ {fixture}: conforms to JSON Schema")
        else:
            print(f"❌ {fixture}: JSON Schema violations\n{output}")
            failures += 1
        turtle = published_turtle(fixture)
        jsonld = rdflib.Graph().parse(data=text, format="json-ld")
        if isomorphic(jsonld, rdflib.Graph().parse(turtle, format="turtle")):
            print(f"✅ {example}: RDF matches {turtle}")
        else:
            print(f"❌ {example}: RDF differs from {turtle} (stale? run make gen-rdf)")
            failures += 1
        for document, graph in (
            (example, lexical_graph(text, "json-ld")),
            (turtle, lexical_graph(turtle.read_text(), "turtle")),
        ):
            conforms, messages = shacl_report(with_store(graph, store, class_name), module["shapes"])
            if conforms:
                print(f"✅ {document}: conforms to SHACL")
            else:
                print(f"❌ {document}: SHACL violations {messages}")
                failures += 1
        data = yaml.safe_load(Path(fixture).read_text())
        if any(c.get("selector") for c in citations(data)):
            graph = rdflib.Graph().parse(data=text, format="json-ld")
            changed = rdflib.Graph().parse(data=build(module, class_name, fixture, change_selector(data)), format="json-ld")
            source = rdflib.URIRef(module["view"].get_uri(module["view"].get_slot("source"), expand=True))
            source_file = rdflib.URIRef(module["view"].get_uri(module["view"].get_slot("sourceFile"), expand=True))
            cited = lambda g: set(g.objects(None, source))
            def records(g):
                merged = with_store(g, store)
                described = {r for f in cited(g) for r in merged.subjects(source_file, f)}
                return {t for t in merged if t[0] in described}
            if cited(changed) == cited(graph) and records(changed) == records(graph) and records(graph) and not isomorphic(changed, graph):
                print(f"✅ {example}: changing a selector changes the citation, not the cited files or the Evidence records describing them")
            else:
                print(f"❌ {example}: changing a selector changed the cited files or their Evidence records, or nothing")
                failures += 1
        claimants = set(jsonld.objects(None, ASSERTED_BY))
        missing = claimants - described_agents(store)
        if not claimants:
            pass
        elif not missing:
            print(f"✅ {example}: every agent it names in assertedBy has an AgentClaim")
        else:
            print(f"❌ {example}: no AgentClaim describes {sorted(map(str, missing))}")
            failures += 1
        if class_name in OPEN_BASES:
            base, required = OPEN_BASES[class_name]
            graph = with_store(lexical_graph(text, "json-ld"), store, class_name) + classes
            conforms, messages = shacl_report(as_extension(module["view"], graph, class_name), module["shapes"])
            if conforms:
                print(f"✅ {example} as an outside {base} subclass: conforms to the open {base} shape")
            else:
                print(f"❌ {example} as an outside {base} subclass: SHACL violations {messages}")
                failures += 1
            conforms, _ = shacl_report(as_extension(module["view"], graph, class_name, without=required), module["shapes"])
            if not conforms:
                print(f"✅ {example} as an outside {base} subclass without {required}: the {base} shape rejects it")
            else:
                print(f"❌ {example} as an outside {base} subclass without {required}: SHACL accepts it")
                failures += 1
        elif class_name != "Evidence":
            graph = with_store(lexical_graph(text, "json-ld"), store, class_name) + classes
            conforms, messages = shacl_report(graph, module["shapes"])
            if conforms:
                print(f"✅ {example} with the class hierarchy: conforms to its own shape and the open base shapes")
            else:
                print(f"❌ {example} with the class hierarchy: SHACL violations {messages}")
                failures += 1
            own = class_uri(module["view"], class_name)
            shapes = rejecting_shapes(with_undeclared_field(module["view"], graph, class_name), module["shapes"])
            if shapes == {own}:
                print(f"✅ {example} with an undeclared field: only the {class_name} shape rejects it")
            else:
                print(f"❌ {example} with an undeclared field: rejected by {sorted(map(str, shapes)) or 'no shape'}")
                failures += 1

    named = agents_named_in_records(SchemaView(SCHEMA))
    missing = sorted(set(named) - described_agents(store))
    if not missing:
        print(f"✅ every agent the playground records name in {', '.join(AGENT_SLOTS)} has an AgentClaim ({len(named)} agents)")
    for agent in missing:
        print(f"❌ no AgentClaim describes {agent}, named in {named[agent][0]}"
              + (f" and {len(named[agent]) - 1} other record(s)" if len(named[agent]) > 1 else ""))
        failures += 1

    for record, path in zip(store["agent_claim_records"], store["agent_claim_paths"]):
        if not revisions(record):
            continue
        problems = revision_problems(record, store)
        if not problems:
            print(f"✅ {path}: describes the same agent as the AgentClaim it revises")
        else:
            print(f"❌ {path}: a revision must describe the same agent as the AgentClaim it revises ({problems[0]})")
            failures += 1

    for record, path in zip(store["agent_claim_records"], store["agent_claim_paths"]):
        if (None, IS_VERSION_OF, None) not in record:
            continue
        problems = version_problems(record, store)
        if not problems:
            print(f"✅ {path}: an AgentClaim describes the software it isVersionOf as a software agent")
        else:
            print(f"❌ {path}: isVersionOf must name an agent described as a software agent ({problems[0]})")
            failures += 1

    for invalid in sorted(glob.glob(INVALID_GLOB)):
        content = Path(invalid).read_text()
        expected = content.splitlines()[0].removeprefix("# expect:").strip()
        class_name = invalid_class(content)
        module = module_for(class_name)
        valid, output = json_schema_check(invalid, class_name)
        if REVISION_MARK in content:
            graph = lexical_graph(build(module, class_name, invalid), "json-ld")
            conforms, messages = shacl_report(with_store(graph, store, class_name), module["shapes"])
            problems = revision_problems(graph, store)
            if valid and conforms and problems:
                print(f"✅ {invalid}: JSON Schema and SHACL accept it, and the revision check rejects it ({problems[0]})")
            else:
                print(f"❌ {invalid}: expected JSON Schema and SHACL to accept it and the revision check to reject it"
                      f" (JSON Schema {valid}, SHACL {conforms}, revision check {problems or 'accepts it'})\n{output}")
                failures += 1
            continue
        if VERSION_MARK in content:
            graph = lexical_graph(build(module, class_name, invalid), "json-ld")
            conforms, messages = shacl_report(with_store(graph, store, class_name), module["shapes"])
            problems = version_problems(graph, store)
            if valid and conforms and problems:
                print(f"✅ {invalid}: JSON Schema and SHACL accept it, and the isVersionOf check rejects it ({problems[0]})")
            else:
                print(f"❌ {invalid}: expected JSON Schema and SHACL to accept it and the isVersionOf check to reject it"
                      f" (JSON Schema {valid}, SHACL {conforms}, isVersionOf check {problems or 'accepts it'})\n{output}")
                failures += 1
            continue
        if GRAPH_MARK in content:
            if valid:
                print(f"✅ {invalid}: JSON Schema accepts it alone")
            else:
                print(f"❌ {invalid}: expected JSON Schema to accept it alone\n{output}")
                failures += 1
        elif not valid and expected in output:
            print(f"✅ {invalid}: JSON Schema rejects it ({expected})")
        else:
            print(f"❌ {invalid}: expected JSON Schema rejection with '{expected}'\n{output}")
            failures += 1
        graph = lexical_graph(build(module, class_name, invalid), "json-ld")
        merged = with_store(graph, store, None if GRAPH_MARK in content else class_name)
        conforms, messages = shacl_report(merged, module["shapes"])
        mark = next((line for line in content.splitlines() if line.startswith("# shacl: not enforced")), None)
        if mark:
            reason = mark.removeprefix("# shacl: not enforced").strip() or "(a LinkML rule; not expressed in SHACL)"
            if conforms:
                print(f"ℹ️  {invalid}: SHACL accepts it {reason}")
            else:
                print(f"❌ {invalid}: marked 'shacl: not enforced' but SHACL rejects it ({messages[0][:80]})")
                failures += 1
        elif not conforms:
            print(f"✅ {invalid}: SHACL rejects it ({messages[0][:80]})")
        else:
            print(f"❌ {invalid}: SHACL accepts it")
            failures += 1

    if failures:
        sys.exit(f"{failures} example check(s) failed")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("generate", "check"):
        sys.exit(__doc__)
    main(sys.argv[1])
