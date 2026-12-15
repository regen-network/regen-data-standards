#!/usr/bin/env python3
"""Generate, version and check the published schema artifacts.

    python3 scripts/schema-artifacts.py generate [context|json-schema|shacl|linkml ...]
    python3 scripts/schema-artifacts.py bundle
    python3 scripts/schema-artifacts.py check [--base REF]

Run from the schema/ directory. Artifacts are generated from src/schema.yaml
and its imports, for the version that src/schema.yaml declares, into
versions/<version>/:

- context.jsonld: the JSON-LD context (gen-jsonld-context --xsd-anyuri-as-iri,
  so uri and uriorcurie values are IRI nodes), with the corrections described
  in corrected_context;
- json-schema.json: the JSON Schema (gen-json-schema
  --include-range-class-descendants, the options linkml-validate uses), with
  a $id unique to the version, https://framework.regen.network/versions/
  <version>/json-schema.json (see json_schema_id),
  and each rule's title on its then and else subschemas (titled_rules);
- shacl.ttl: the SHACL shapes (gen-shacl), unchanged except that each
  sh:ignoredProperties list is sorted and the graph is serialized canonically,
  so that regenerating it gives the same bytes on any Python version
  (sorted_ignored_properties);
- linkml.yaml: the schema with its imports merged (gen-linkml --mergeimports),
  so that generation and validation can be reproduced without fetching
  imports;
- hierarchy.ttl: the rdfs:subClassOf and rdfs:subPropertyOf triples of the
  schema's rfs: classes and slots (scripts/gen-hierarchy.py), serialized
  canonically. Instances carry only their most specific class: loaded with
  them, the hierarchy lets the open base shapes (Claim, Evaluation) apply to
  every claim type and kind of evaluation.

`bundle` copies the JSON-LD examples (examples/*.jsonld) into
versions/<version>/examples/, and the records they reference
(examples/records/*.jsonld: the Evidence records that describe the files
claims, evaluations and requirements cite, the Activity records that Evidence
names by IRI, and the Reviews that evaluations name) into
versions/<version>/records/, with the version's context. It
writes the version's entry in versions/manifest.json: the source revision (the
git tree hash of src/), the generator versions, the files and their SHA-256
digests, the validation entry points, the examples and the records.

`check` checks the bundle offline: every file the manifest lists exists and
has its digest, and every file in versions/ is listed; every entry point
exists in the version's JSON Schema and SHACL shapes; every example of every
version is accepted, or, if invalid, rejected only on the paths the manifest
names, by both validators, with no network access. SHACL checks each example
with the version's records and hierarchy, as a graph store holds them, as
claim-examples.py does: an AgentClaim with none, since the agents it names
are rids; an Activity document or records file with the other Activity
records, since a correction names the Activity it replaces; an Evidence
document or records file with the Activity records and the other Evidence
records, since a revision names the Evidence it revises; and any other
document with every record. A record is never merged with its own stored
copy: merged with itself, a blank node in it, such as an Evidence digest,
would be duplicated. For the version
src/schema.yaml declares, it also checks that src/ is the source the manifest
records, that regenerating the artifacts gives the same bytes, that its
examples are those of examples/, and that its manifest entry is the one
`bundle` would write. With --base REF, every version in REF's
manifest must be unchanged: a published version is immutable, so changed
definitions need a new version.

An older version is generated from a checkout of its source. bundle records
--commit as a full SHA, and only if that commit's schema/src is the source's
tree; check compares them again for every version whose commit is in the
local history:

    git archive <commit> schema | tar -x -C <dir>
    python3 scripts/schema-artifacts.py generate --source <dir>/schema --version <v>
    python3 scripts/schema-artifacts.py bundle --source <dir>/schema --version <v> --commit <commit>
"""

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import uuid
from collections import Counter
from importlib.metadata import version as package_version
from pathlib import Path

import jsonschema
import rdflib
from jsonschema.exceptions import best_match
from linkml_runtime.utils.schemaview import SchemaView
from pyshacl import validate as shacl_validate
from rdflib.collection import Collection
from rdflib.compare import to_canonical_graph
from rdflib.namespace import SH

VERSIONS = Path("versions")
MANIFEST = VERSIONS / "manifest.json"
ARTIFACTS = {
    "context": "context.jsonld",
    "json-schema": "json-schema.json",
    "shacl": "shacl.ttl",
    "linkml": "linkml.yaml",
    "hierarchy": "hierarchy.ttl",
}
# Classes whose records are documents of their own, and so entry points, besides
# Claim and its concrete subclasses: Evidence describes the files that claims
# cite, Evidence names the Activity that generated it by IRI, an evaluation names
# the Review it was made in, and requirements, requirement sets and claim sets are
# published on their own.
RECORD_CLASSES = ("Evidence", "GenericActivity", "Capture", "Review", "GenericRequirement",
                  "RequirementSet", "ClaimSet")
ACTIVITY_CLASSES = {"GenericActivity", "Capture", "Review"}
# The packages whose versions shape the artifacts' bytes: rdflib serializes
# shacl.ttl, PyYAML writes linkml.yaml.
GENERATORS = ("linkml", "linkml-runtime", "rdflib", "PyYAML")
# The slots each invalid JSON-LD example is expected to violate, and no other.
INVALID_EXAMPLES = {
    "c06-mvp-claim-domain-invalid.jsonld": ["practices"],
}
# Generators iterate over sets: fix the hash seed so their output order is
# stable.
GENERATOR_ENV = {**os.environ, "PYTHONHASHSEED": "0"}


def run(*args):
    result = subprocess.run(args, capture_output=True, text=True, env=GENERATOR_ENV)
    if result.returncode != 0:
        sys.exit(f"{' '.join(args)} failed\n{result.stderr}")
    return result.stdout


def schema_version(source):
    version = SchemaView(str(source / "src/schema.yaml")).schema.version
    if not version:
        sys.exit(f"{source}/src/schema.yaml declares no version")
    return version


# --- JSON-LD context ---------------------------------------------------------


def corrected_context(view, context):
    """Return the generated context, corrected so that it gives the same RDF
    as the Turtle output for every class of the composed schema.

    gen-jsonld-context writes one term per slot name. Where classes give a
    slot name different meanings (File.description is dcterms:description,
    every other description is schema:description), the term keeps one of
    them. Each slot name keeps the meaning most classes give it; a class that
    gives it another gets a type-scoped context (JSON-LD 1.1) redefining the
    term for nodes of that type. Enum-valued terms get "@type": "@vocab" and a
    scoped context mapping each permissible value to its meaning, so that
    "COMMUNITY" expands to rfs:Community instead of a string literal. An enum
    with no meanings stays a string, as in the Turtle output. An enum where
    only some values have a meaning is refused: JSON-LD would make every value
    an IRI, where the Turtle output keeps a value without a meaning a string.
    """
    prefixes = {k: v for k, v in context.items() if isinstance(v, str) and not k.startswith("@")}
    vocab = context["@vocab"]

    def expand(curie):
        if curie.startswith(("http://", "https://")):
            return curie
        prefix, _, local = curie.partition(":")
        if local and prefix in prefixes:
            return prefixes[prefix] + local
        return vocab + curie

    def generated(term):
        term = term if isinstance(term, dict) else {"@id": term}
        kind = term.get("@type")
        return expand(term["@id"]), kind if kind in (None, "@id") else expand(kind)

    def meaning(slot):
        """(IRI, kind) of a slot as a class induces it: kind is an enum name,
        "@id", an XSD datatype IRI, or None for a plain string."""
        iri = expand(slot.slot_uri) if slot.slot_uri else vocab + slot.name
        enum = view.get_enum(slot.range)
        if enum:
            # An enum without meanings is written as strings in Turtle.
            without = [text for text, pv in enum.permissible_values.items() if not pv.meaning]
            if len(without) == len(enum.permissible_values):
                return iri, None
            if without:
                sys.exit(
                    f"enum {enum.name}: {', '.join(without)} has no meaning while other values do. "
                    "A JSON-LD term turns every value of such an enum into an IRI, where the Turtle "
                    "output keeps a value without a meaning as a string: give every value a meaning."
                )
            return iri, ("enum", slot.range)
        if slot.range in view.all_classes():
            return iri, "@id"
        datatype = view.induced_type(slot.range).uri
        if datatype == "xsd:string":
            return iri, None
        if datatype == "xsd:anyURI":
            return iri, "@id"
        return iri, expand(datatype)

    def definition(slot, kind):
        term = {"@id": slot.slot_uri or slot.name}
        if isinstance(kind, tuple):
            enum = view.get_enum(kind[1])
            term["@type"] = "@vocab"
            term["@context"] = {
                text: pv.meaning for text, pv in enum.permissible_values.items()
            }
        elif kind == "@id":
            term["@type"] = "@id"
        elif kind:
            term["@type"] = view.induced_type(slot.range).uri
        return term

    uses = {}  # slot name -> {meaning: [(class, induced slot)]}
    for class_name in view.all_classes():
        for slot in view.class_induced_slots(class_name):
            # Identifier slots are aliases of @id ("id": "@id").
            if slot.name in context and not slot.identifier:
                uses.setdefault(slot.name, {}).setdefault(meaning(slot), []).append((class_name, slot))

    corrected = {"@version": 1.1, **context}
    scoped = {}  # class name -> {slot name: term definition}
    for name, meanings in uses.items():
        current = generated(context[name])
        counts = Counter({m: len(classes) for m, classes in meanings.items()})
        # Most classes first; on a tie, the generated meaning, then by name.
        chosen = sorted(counts, key=lambda m: (-counts[m], m != current, repr(m)))[0]
        if chosen != current:
            corrected[name] = definition(meanings[chosen][0][1], chosen[1])
        for other, classes in meanings.items():
            if other != chosen:
                for class_name, slot in classes:
                    scoped.setdefault(class_name, {})[name] = definition(slot, other[1])
    # gen-jsonld-context also scopes a term to a class whose slot_usage narrows
    # the slot's range, but without the corrections above (a uriorcurie stays
    # an xsd:anyURI literal): derive each such term again from the class.
    for class_name in view.all_classes():
        term = context.get(class_name)
        if isinstance(term, dict) and isinstance(term.get("@context"), dict):
            for slot in view.class_induced_slots(class_name):
                if slot.name in term["@context"] and slot.name in uses:
                    scoped.setdefault(class_name, {}).setdefault(slot.name, definition(slot, meaning(slot)[1]))
    for class_name, terms in sorted(scoped.items()):
        term = corrected[class_name]
        term = dict(term) if isinstance(term, dict) else {"@id": term}
        term["@context"] = dict(sorted(terms.items()))
        corrected[class_name] = term
    return corrected


# --- Generation --------------------------------------------------------------


def json_schema_id(view, version):
    """The $id of a version's JSON Schema: unique per version, so that a
    validator can hold several versions at once. It sits under
    https://framework.regen.network/versions/, beside the schema's id
    (https://framework.regen.network/schema/) rather than under it: the
    schema's id is also the rfs: vocabulary namespace, where
    .../schema/versions would be the IRI of a term named versions. The claim
    service names each version's hierarchy graph under the same prefix
    (claims ADR 0005 D5)."""
    base = view.schema.id.rstrip("/").rsplit("/", 1)[0]
    return f"{base}/versions/{version}/{ARTIFACTS['json-schema']}"


def generate_artifact(kind, schema, version=None):
    if kind == "context":
        context = json.loads(run("gen-jsonld-context", "--xsd-anyuri-as-iri", str(schema)))["@context"]
        document = {"@context": corrected_context(SchemaView(str(schema)), context)}
        return json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    if kind == "json-schema":
        # gen-json-schema gives every version the schema's id as $id; replace
        # it, and add the rules' titles. The output is printed as
        # gen-json-schema prints it, so nothing else changes.
        text = run("gen-json-schema", "--include-range-class-descendants", str(schema))
        view = SchemaView(str(schema))
        document = json.loads(text)
        ending = text[len(text.rstrip("\n")):]
        if json.dumps(document, indent=4) + ending != text:
            sys.exit("gen-json-schema no longer prints as json.dumps(indent=4): update generate_artifact")
        if version is None or document.get("$id") != view.schema.id:
            sys.exit(f"cannot set the $id of the JSON Schema of {schema} (version {version})")
        document["$id"] = json_schema_id(view, version)
        titled_rules(view, document)
        return json.dumps(document, indent=4) + ending
    if kind == "shacl":
        shapes = rdflib.Graph().parse(data=run("gen-shacl", str(schema)), format="turtle")
        return canonical_turtle(sorted_ignored_properties(shapes))
    if kind == "linkml":
        return run("gen-linkml", "--mergeimports", "--no-metadata", "-f", "yaml", str(schema))
    if kind == "hierarchy":
        return canonical_turtle(script("gen-hierarchy").hierarchy(SchemaView(str(schema))))
    raise ValueError(kind)


def titled_rules(view, schema):
    """Copy each rule's title onto its then and else subschemas.

    A rule fails only inside its then, or its else, so every error of a rule
    passes through one of them, and the claim service names the rule from the
    title of the nearest one (claims ADR 0003 D6). LinkML writes neither a
    rule's title nor its description into the JSON Schema. Its
    jsonschemagen.handle_class (1.8.6 and 1.11.1) takes a class's rules from
    class_ancestors, the class first, each followed by its inverse when it is
    bidirectional, and writes them as the first entries of the class's allOf,
    or into the class's own subschema when there is only one. A class with
    one rule has no subschema of the rule's own, and its subschema already
    has the class's title, so the title goes on then and else."""
    for name, subschema in schema["$defs"].items():
        if name not in view.all_classes():
            continue
        rules = []
        for ancestor in view.class_ancestors(name):
            for rule in view.get_class(ancestor).rules or []:
                if not rule.title:
                    sys.exit(f"a rule of {ancestor} has no title: give it one written for the submitter")
                rules += [rule] * (2 if rule.bidirectional else 1)
        if not rules:
            continue
        if len(rules) == 1:
            placed = [subschema]
        else:
            placed = subschema.get("allOf", [])[: len(rules)]
            if any(set(entry) - {"if", "then", "else"} for entry in placed):
                placed = []
        if len(placed) != len(rules) or not all("then" in entry or "else" in entry for entry in placed):
            sys.exit(f"cannot find the {len(rules)} rule(s) of {name} in the JSON Schema: has LinkML changed how it writes rules?")
        for rule, entry in zip(rules, placed):
            for branch in ("then", "else"):
                if isinstance(entry.get(branch), dict):
                    entry[branch]["title"] = rule.title


def sorted_ignored_properties(shapes):
    """The shapes, with each sh:ignoredProperties list sorted. gen-shacl builds
    these lists from a set, and a fixed PYTHONHASHSEED gives a different order
    on Python 3.10 and 3.11, which changed the string hash; SHACL gives the
    order no meaning."""
    for shape, head in list(shapes.subject_objects(SH.ignoredProperties)):
        properties = sorted(Collection(shapes, head))
        Collection(shapes, head).clear()
        shapes.remove((shape, SH.ignoredProperties, head))
        shapes.add((shape, SH.ignoredProperties, Collection(shapes, rdflib.BNode(), properties).uri))
    return shapes


def canonical_turtle(graph):
    """Turtle whose blank node labels and order depend only on the graph, so
    that regenerating it gives the same bytes."""
    canonical = rdflib.Graph()
    for triple in to_canonical_graph(graph):
        canonical.add(triple)
    for prefix, namespace in graph.namespaces():
        canonical.bind(prefix, namespace)
    return canonical.serialize(format="turtle")


def script(name):
    """A script of this directory, loaded as a module (its file name has a dash)."""
    path = Path(__file__).with_name(f"{name}.py")
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def generate(source, version, kinds):
    out = VERSIONS / version
    out.mkdir(parents=True, exist_ok=True)
    for kind in kinds:
        (out / ARTIFACTS[kind]).write_text(generate_artifact(kind, source / "src/schema.yaml", version))
        print(f"✅ {out / ARTIFACTS[kind]}")


# --- Manifest ----------------------------------------------------------------


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def git_blob(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def git_tree(directory):
    """The git tree hash of a flat directory of regular files, as
    `git rev-parse <commit>:<directory>` prints it for a commit containing
    exactly these files."""
    entries = b""
    for path in sorted(Path(directory).iterdir()):
        if not path.is_file():
            sys.exit(f"{path}: only regular files are expected in {directory}")
        entries += b"100644 " + path.name.encode() + b"\0" + bytes.fromhex(git_blob(path.read_bytes()))
    return hashlib.sha1(b"tree %d\0" % len(entries) + entries).hexdigest()


def source_record(source, commit):
    src = source / "src"
    record = {
        "path": "schema/src",
        "gitTree": git_tree(src),
        "files": {p.name: git_blob(p.read_bytes()) for p in sorted(src.iterdir())},
    }
    if commit:
        record["commit"] = commit
    return record


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True)


def commit_tree(commit):
    """(full SHA, git tree hash of its schema/src), or None if the commit is
    not in the local repository."""
    sha = git("rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}")
    if sha.returncode != 0:
        return None
    sha = sha.stdout.strip()
    tree = git("rev-parse", "--verify", "--quiet", f"{sha}:schema/src")
    return sha, tree.stdout.strip() if tree.returncode == 0 else None


def verified_commit(commit, source):
    """The full SHA of commit, after checking that its schema/src is the
    source a version is generated from, so the manifest never records a
    commit its files did not come from."""
    resolved = commit_tree(commit)
    if resolved is None:
        sys.exit(f"--commit {commit}: not a commit in this repository")
    sha, tree = resolved
    expected = git_tree(source / "src")
    if tree != expected:
        sys.exit(f"--commit {commit}: its schema/src is tree {tree}, but {source}/src is {expected}")
    return sha


def entry_points(view, version):
    """Claim and every concrete class that specializes it, and the classes of
    records that are documents of their own (RECORD_CLASSES)."""
    points = {}
    names = set(view.class_descendants("Claim")) | {n for n in RECORD_CLASSES if n in view.all_classes()}
    for name in sorted(names):
        if view.get_class(name).abstract:
            continue
        points[name] = {
            "class": view.get_uri(name, expand=True),
            "jsonSchema": f"{version}/{ARTIFACTS['json-schema']}#/$defs/{name}",
            "shaclShape": view.get_uri(name, expand=True),
        }
    return points


def manifest_entry(source, version, commit):
    """The manifest entry of a version, from its files in versions/<version>/."""
    out = VERSIONS / version
    examples = []
    for path in sorted((out / "examples").glob("*.jsonld")):
        # .get: a root without @type is reported by check_examples, not a crash here.
        record = {"path": f"{version}/examples/{path.name}", "entryPoint": json.loads(path.read_text()).get("@type")}
        if path.name in INVALID_EXAMPLES:
            record["valid"] = False
            record["violates"] = INVALID_EXAMPLES[path.name]
        else:
            record["valid"] = True
        record["sha256"] = sha256(path)
        examples.append(record)
    records = [
        {"path": f"{version}/records/{path.name}", "class": record_class(path), "sha256": sha256(path)}
        for path in sorted((out / "records").glob("*.jsonld"))
    ]
    view = SchemaView(str(out / ARTIFACTS["linkml"]))
    files = {
        kind: {"path": f"{version}/{name}", "sha256": sha256(out / name)}
        for kind, name in ARTIFACTS.items()
    }
    files["json-schema"]["id"] = json.loads((out / ARTIFACTS["json-schema"]).read_text())["$id"]
    return {
        "source": source_record(source, commit),
        "generators": {name: package_version(name) for name in GENERATORS},
        "files": files,
        "entryPoints": entry_points(view, version),
        "examples": examples,
        "records": records,
    }


def record_class(path):
    """The class of every record in a records file (a JSON-LD @graph)."""
    classes = {node["@type"] for node in json.loads(Path(path).read_text())["@graph"]}
    if len(classes) != 1:
        sys.exit(f"{path}: expected records of one class, found {sorted(classes)}")
    return classes.pop()


def bundle(source, version, commit):
    if commit:
        commit = verified_commit(commit, source)  # before anything is written
    out = VERSIONS / version
    context = json.loads((out / ARTIFACTS["context"]).read_text())["@context"]
    examples_dir = out / "examples"
    if examples_dir.exists():
        shutil.rmtree(examples_dir)
    examples_dir.mkdir()
    for example in sorted((source / "examples").glob("*.jsonld")):
        (examples_dir / example.name).write_text(with_context(example, context))
    records_dir = out / "records"
    if records_dir.exists():
        shutil.rmtree(records_dir)
    records = sorted((source / "examples" / "records").glob("*.jsonld"))
    if records:
        records_dir.mkdir()
    for record in records:
        (records_dir / record.name).write_text(with_context(record, context))
    manifest = read_manifest()
    manifest["versions"][version] = manifest_entry(source, version, commit)
    manifest["versions"] = dict(sorted(manifest["versions"].items(), key=lambda kv: version_key(kv[0])))
    manifest["latest"] = list(manifest["versions"])[-1]
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"✅ {MANIFEST}: {version}")


def with_context(path, context):
    """The JSON-LD document at path, with the version's context."""
    document = json.loads(Path(path).read_text())
    document["@context"] = context
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def version_key(version):
    return tuple(int(part) for part in version.split("."))


def read_manifest(text=None):
    if text is None:
        if not MANIFEST.exists():
            return {"schema": "https://framework.regen.network/schema/", "latest": None, "versions": {}}
        text = MANIFEST.read_text()
    return json.loads(text)


# --- Validation --------------------------------------------------------------


def block_network():
    """Fail any attempt to open a network connection: contexts, imports and
    shapes must all come from the bundle."""

    def refuse(*args, **kwargs):
        raise RuntimeError("network access attempted during offline validation")

    socket.socket.connect = refuse
    socket.create_connection = refuse


def data_form(view, value):
    """The LinkML data form of a JSON-LD document: JSON-LD keywords removed,
    and the "@type" of a node whose class has a type designator (such as a
    selector's selectorType) written back as that slot, as a CURIE."""
    if isinstance(value, list):
        return [data_form(view, v) for v in value]
    if not isinstance(value, dict):
        return value
    out = {k: data_form(view, v) for k, v in value.items() if not k.startswith("@")}
    class_name = value.get("@type")
    if isinstance(class_name, str) and class_name in view.all_classes():
        for slot in view.class_induced_slots(class_name):
            if slot.designates_type:
                out[slot.name] = view.get_uri(view.get_class(class_name))
    return out


def json_schema_errors(schema, entry_point, document):
    """(message, top-level field) of each error, as linkml-validate reports it."""
    validator = jsonschema.Draft201909Validator(
        {"$schema": schema["$schema"], "$defs": schema["$defs"], "$ref": f"#/$defs/{entry_point}"},
        format_checker=jsonschema.Draft201909Validator.FORMAT_CHECKER,
    )
    errors = []
    for error in validator.iter_errors(document):
        error = best_match([error])
        path = list(error.absolute_path)
        errors.append((error.message, path[0] if path else None))
    return errors


def lexical_graph(text, format):
    """Parse RDF keeping lexical forms as written (a Z stays Z, not +00:00)."""
    rdflib.NORMALIZE_LITERALS = False
    try:
        return rdflib.Graph().parse(data=text, format=format)
    finally:
        rdflib.NORMALIZE_LITERALS = True


def has_root_type(document, class_iri):
    """Whether the root node of a JSON-LD document has the RDF type class_iri.

    Neither validator checks this. SHACL conforms when no node has the target
    class, and the JSON Schema checks the LinkML data form, which has no
    @type. So the root of a copy of the document is named with a fresh IRI,
    and the copy's graph must give that node the type. A term the context
    maps to @id, such as id, is dropped from the copy first: a node object
    cannot have both. The published example is unchanged.
    """
    contexts = document.get("@context")
    contexts = contexts if isinstance(contexts, list) else [contexts]
    aliases = {
        term
        for context in contexts
        if isinstance(context, dict)
        for term, definition in context.items()
        if definition == "@id" or (isinstance(definition, dict) and definition.get("@id") == "@id")
    }
    root = rdflib.URIRef(f"urn:uuid:{uuid.uuid4()}")
    probe = {k: v for k, v in document.items() if k != "@id" and k not in aliases}
    probe["@id"] = str(root)
    graph = rdflib.Graph().parse(data=json.dumps(probe), format="json-ld")
    return (root, rdflib.RDF.type, rdflib.URIRef(class_iri)) in graph


def shacl_results(shapes, graph):
    """(message, path) of each SHACL result."""
    conforms, results, _ = shacl_validate(graph, shacl_graph=shapes)
    found = []
    for result in results.subjects(rdflib.RDF.type, SH.ValidationResult):
        message = results.value(result, SH.resultMessage)
        path = results.value(result, SH.resultPath)
        found.append((str(message), str(path) if path is not None else None))
    return conforms, found


def check_examples(version, entry, failures):
    out = VERSIONS / version
    schema = json.loads((out / ARTIFACTS["json-schema"]).read_text())
    shapes = rdflib.Graph().parse(out / ARTIFACTS["shacl"], format="turtle")
    view = SchemaView(str(out / ARTIFACTS["linkml"]))
    hierarchy = lexical_graph((out / ARTIFACTS["hierarchy"]).read_text(), "turtle")
    # The records, one at a time, as a graph store holds them. A document is
    # checked with the records it can reference, as claim-examples.py does,
    # but never with its own stored copy, found by the IRIs it types with a
    # record class: merged with itself, a blank node in it would be
    # duplicated.
    records = []
    for record in entry.get("records", []):
        document = json.loads((VERSIONS / record["path"]).read_text())
        for node in document["@graph"]:
            text = json.dumps({"@context": document["@context"], **node})
            records.append((record["class"], lexical_graph(text, "json-ld")))
    activity_types = {rdflib.URIRef(view.get_uri(name, expand=True)) for name in ACTIVITY_CLASSES}
    evidence_type = rdflib.URIRef(view.get_uri("Evidence", expand=True))

    def others(class_name, graph):
        merged = rdflib.Graph()
        if class_name == "AgentClaim":
            return merged
        if class_name in ACTIVITY_CLASSES:
            own = {s for s, kind in graph.subject_objects(rdflib.RDF.type) if kind in activity_types}
        elif class_name == "Evidence":
            own = set(graph.subjects(rdflib.RDF.type, evidence_type))
        else:
            own = set()
        for name, record in records:
            if class_name in ACTIVITY_CLASSES and name not in ACTIVITY_CLASSES:
                continue
            if not own.intersection(record.subjects()):
                merged += record
        return merged

    for record in entry.get("records", []):
        path = VERSIONS / record["path"]
        text = path.read_text()
        graph = lexical_graph(text, "json-ld")
        errors = [
            error
            for node in json.loads(text)["@graph"]
            for error in json_schema_errors(schema, record["class"], data_form(view, node))
        ]
        conforms, results = shacl_results(shapes, graph + others(record["class"], graph) + hierarchy)
        if errors:
            failures.append(f"{path}: JSON Schema rejects a record: {errors[0][0]}")
        if not conforms:
            failures.append(f"{path}: SHACL rejects a record: {results[0][0][:100]}")
        if not errors and conforms:
            print(f"✅ {path}: every record valid for {record['class']} (JSON Schema, SHACL)")
    for example in entry["examples"]:
        path = VERSIONS / example["path"]
        text = path.read_text()
        entry_point = example["entryPoint"]
        if entry_point not in entry["entryPoints"]:
            failures.append(f"{path}: entry point {entry_point} is not in the manifest")
            continue
        document = json.loads(text)
        class_iri = entry["entryPoints"][entry_point]["class"]
        if not has_root_type(document, class_iri):
            failures.append(f"{path}: its root node does not have the entry point's type {class_iri}")
            continue
        errors = json_schema_errors(schema, entry_point, data_form(view, document))
        # As a graph store holds it: with the hierarchy and the records it
        # can reference.
        graph = lexical_graph(text, "json-ld")
        graph = graph + hierarchy + others(entry_point, graph)
        conforms, results = shacl_results(shapes, graph)
        if example["valid"]:
            if errors:
                failures.append(f"{path}: JSON Schema rejects it: {errors[0][0]}")
            if not conforms:
                failures.append(f"{path}: SHACL rejects it: {results[0][0][:100]}")
            if not errors and conforms:
                print(f"✅ {path}: valid for {entry_point} (JSON Schema, SHACL)")
            continue
        allowed = set(example["violates"])
        allowed_iris = {view.get_uri(view.induced_slot(s, entry_point), expand=True) for s in allowed}
        outside = [e for e in errors if e[1] not in allowed]
        outside += [r for r in results if r[1] not in allowed_iris]
        if not errors:
            failures.append(f"{path}: JSON Schema accepts it")
        if conforms:
            failures.append(f"{path}: SHACL accepts it")
        if outside:
            failures.append(f"{path}: violations outside {sorted(allowed)}: {outside[:3]}")
        if errors and not conforms and not outside:
            print(f"✅ {path}: rejected for {entry_point} on {sorted(allowed)} only (JSON Schema, SHACL)")


def check_files(version, entry, failures):
    out = VERSIONS / version
    listed = set()
    for record in [*entry["files"].values(), *entry["examples"], *entry.get("records", [])]:
        path = VERSIONS / record["path"]
        listed.add(path)
        if not path.exists():
            failures.append(f"{path}: missing")
        elif sha256(path) != record["sha256"]:
            failures.append(f"{path}: SHA-256 differs from the manifest")
    for path in sorted(p for p in out.rglob("*") if p.is_file()):
        if path not in listed:
            failures.append(f"{path}: not in {MANIFEST}")
    schema = json.loads((out / ARTIFACTS["json-schema"]).read_text())
    expected_id = json_schema_id(SchemaView(str(out / ARTIFACTS["linkml"])), version)
    if schema.get("$id") != expected_id or entry["files"]["json-schema"].get("id") != expected_id:
        failures.append(f"{out / ARTIFACTS['json-schema']}: $id must be {expected_id}, in the file and the manifest")
    shapes = rdflib.Graph().parse(out / ARTIFACTS["shacl"], format="turtle")
    for name, point in entry["entryPoints"].items():
        if name not in schema["$defs"]:
            failures.append(f"{version}: entry point {name} is not in {ARTIFACTS['json-schema']}")
        if (rdflib.URIRef(point["shaclShape"]), rdflib.RDF.type, SH.NodeShape) not in shapes:
            failures.append(f"{version}: entry point {name} has no shape in {ARTIFACTS['shacl']}")


def check_current(version, entry, failures):
    """The version src/ declares must be generated from src/ as it is now."""
    if entry["source"]["gitTree"] != git_tree(Path("src")):
        failures.append(
            f"src/ differs from the source of {version} in {MANIFEST}: run make gen-schema-artifacts, "
            f"or, if {version} is published, declare a new version in src/schema.yaml first"
        )
        return
    installed = {name: package_version(name) for name in GENERATORS}
    if installed != entry["generators"]:
        failures.append(f"{version} was generated with {entry['generators']}, installed: {installed}")
        return
    out = VERSIONS / version
    for kind, name in ARTIFACTS.items():
        if generate_artifact(kind, Path("src/schema.yaml"), version) != (out / name).read_text():
            failures.append(f"{out / name} is stale: run make gen-schema-artifacts")
    context = json.loads((out / ARTIFACTS["context"]).read_text())["@context"]
    for source_dir, bundled in ((Path("examples"), out / "examples"), (Path("examples/records"), out / "records")):
        for source in sorted(source_dir.glob("*.jsonld")):
            snapshot = bundled / source.name
            if not snapshot.exists() or snapshot.read_text() != with_context(source, context):
                failures.append(f"{snapshot} differs from {source}: run make gen-schema-artifacts")
        sources = {p.name for p in source_dir.glob("*.jsonld")}
        for snapshot in sorted(bundled.glob("*.jsonld")):
            if snapshot.name not in sources:
                failures.append(f"{snapshot} has no {source_dir}/{snapshot.name}: run make gen-schema-artifacts")
    expected = manifest_entry(Path("."), version, entry["source"].get("commit"))
    for key in expected:
        if entry.get(key) != expected[key]:
            if key == "examples":
                listed = {e["path"] for e in entry.get(key, [])}
                found = {e["path"] for e in expected[key]}
                detail = f"unlisted {sorted(found - listed)}, listed without a file {sorted(listed - found)}"
                if listed == found:
                    detail = "records differ from the files"
                failures.append(f"{MANIFEST}: examples of {version}: {detail}: run make gen-schema-artifacts")
            else:
                failures.append(f"{MANIFEST}: {key} of {version} differs from its files: run make gen-schema-artifacts")


def check_commit(version, entry, failures):
    """A recorded commit must have the recorded source tree. CI's shallow
    checkout usually lacks older commits: then it cannot be checked here,
    and bundle checked it when it was recorded."""
    commit = entry["source"].get("commit")
    if not commit:
        return
    resolved = commit_tree(commit)
    if resolved is None:
        print(f"ℹ️  {version}: commit {commit} is not in the local history; its source tree is not compared")
    elif resolved[0] != commit:
        failures.append(f"{version}: commit {commit} is not a full SHA (it resolves to {resolved[0]})")
    elif resolved[1] != entry["source"]["gitTree"]:
        failures.append(
            f"{version}: commit {commit} has schema/src tree {resolved[1]}, "
            f"but the manifest records {entry['source']['gitTree']}"
        )
    else:
        print(f"✅ {version}: commit {commit[:7]} has the recorded source tree")


def check_base(base, manifest, failures):
    """Compare with the versions published in base. Only a base commit whose
    tree has no manifest skips the comparison; any failure to read it fails."""
    path = f"schema/{MANIFEST}"
    commit = git("rev-parse", "--verify", "--quiet", f"{base}^{{commit}}")
    if commit.returncode != 0:
        failures.append(f"--base {base} is not a commit: cannot compare with the published versions")
        return
    commit = commit.stdout.strip()
    listing = git("ls-tree", "--full-tree", commit, "--", path)
    if listing.returncode != 0:
        failures.append(f"cannot read the tree of {base}: {listing.stderr.strip()}")
        return
    if not listing.stdout.strip():
        print(f"ℹ️  {base} has no {MANIFEST}: nothing published to compare")
        return
    shown = git("show", f"{commit}:{path}")
    if shown.returncode != 0:
        failures.append(f"cannot read {path} in {base}: {shown.stderr.strip()}")
        return
    try:
        published = read_manifest(shown.stdout)["versions"]
        if not isinstance(published, dict):
            raise TypeError("versions is not an object")
    except (ValueError, KeyError, TypeError) as error:
        failures.append(f"{path} in {base} is not a readable manifest: {error}")
        return
    for version, entry in published.items():
        if manifest["versions"].get(version) != entry:
            failures.append(f"{version} is published in {base} and must not change: declare a new version")
        else:
            print(f"✅ {version}: unchanged from {base}")


def check(base):
    if not MANIFEST.exists():
        sys.exit(f"{MANIFEST} is missing: run make gen-schema-artifacts")
    block_network()
    manifest = read_manifest()
    current = schema_version(Path("."))
    failures = []
    if current not in manifest["versions"]:
        failures.append(f"{current} (declared in src/schema.yaml) is not in {MANIFEST}: run make gen-schema-artifacts")
    if manifest["latest"] != max(manifest["versions"], key=version_key):
        failures.append(f"{MANIFEST}: latest is not the highest version")
    for folder in sorted(p for p in VERSIONS.iterdir() if p.is_dir()):
        if folder.name not in manifest["versions"]:
            failures.append(f"{folder}: not in {MANIFEST}")
    ids = [entry["files"]["json-schema"].get("id") for entry in manifest["versions"].values()]
    for duplicate in sorted({i for i in ids if ids.count(i) > 1}):
        failures.append(f"{MANIFEST}: several versions have the JSON Schema $id {duplicate}")
    for version, entry in manifest["versions"].items():
        check_files(version, entry, failures)
        check_commit(version, entry, failures)
        check_examples(version, entry, failures)
        if version == current:
            check_current(version, entry, failures)
    if base:
        check_base(base, manifest, failures)
    for failure in failures:
        print(f"❌ {failure}")
    if failures:
        sys.exit(f"{len(failures)} schema artifact check(s) failed")
    count = len(manifest["versions"])
    print(f"✅ {MANIFEST}: {count} version{'s' if count != 1 else ''}, current {current}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate")
    gen.add_argument("kinds", nargs="*", metavar="ARTIFACT", help=f"one of {', '.join(ARTIFACTS)} (default: all)")
    for command in (gen, sub.add_parser("bundle")):
        command.add_argument("--source", type=Path, default=Path("."), help="schema directory to generate from")
        command.add_argument("--version", help="version to generate (default: src/schema.yaml's)")
        if command is not gen:
            command.add_argument("--commit", help="commit the source was taken from")
    chk = sub.add_parser("check")
    chk.add_argument("--base", help="git ref whose published versions must be unchanged")
    args = parser.parse_args()

    if args.command == "check":
        check(args.base)
        return
    version = args.version or schema_version(args.source)
    if args.command == "generate":
        unknown = set(args.kinds) - set(ARTIFACTS)
        if unknown:
            parser.error(f"unknown artifact(s) {sorted(unknown)}: choose from {', '.join(ARTIFACTS)}")
        generate(args.source, version, args.kinds or list(ARTIFACTS))
    else:
        bundle(args.source, version, args.commit)


if __name__ == "__main__":
    main()
