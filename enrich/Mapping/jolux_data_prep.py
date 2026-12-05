from pathlib import Path
import csv
import re
import json
from tqdm import tqdm
from rdflib import Graph, URIRef, RDFS
from rdflib.namespace import split_uri

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CURRENT_FOLDER = Path(__file__).resolve().parents[0]
RESOURCES = CURRENT_FOLDER / "data" / "resources"

JOLUX_TTL = PROJECT_ROOT / "data" / "Fedlex" / "rdf" / "jolux-ontology-owl" / "jolux.ttl"
ELI_OWL = PROJECT_ROOT / "data" / "ELI-release" / "eli.owl"
BENCHMARK_CSV = RESOURCES / "jolux_alignements_eli.csv"

JOLUX = "http://data.legilux.public.lu/resource/ontology/jolux#"
ELI = "http://data.europa.eu/eli/ontology#"


tqdm.write(f"Parsing {JOLUX_TTL.name}...")
g = Graph()
g.parse(JOLUX_TTL, format="turtle")

tqdm.write(f"Parsing {ELI_OWL.name}...")
eli_g = Graph()
eli_g.parse(ELI_OWL, format="xml")


""" UTILS """

def clean_name(uri):
    ns, local = split_uri(uri)
    name = re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', local)
    name = re.sub(r'[_\-]+', ' ', name)
    return name.lower().strip()


def short(uri):
    return str(uri).replace(JOLUX, "jolux:").replace(ELI, "eli:")


""" LISTING THE JOLUX ELEMENTS """

def list_jolux_classes():

    all_jolux_classes = set()

    query = """
    PREFIX rdf:   <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
    PREFIX owl:   <http://www.w3.org/2002/07/owl#>
    PREFIX jolux: <http://data.legilux.public.lu/resource/ontology/jolux#>

    SELECT ?classUri
    WHERE {
        ?classUri rdf:type owl:Class .
        FILTER STRSTARTS(STR(?classUri), STR(jolux:))
    }
    """

    for row in g.query(query):
        all_jolux_classes.add(row.classUri)

    return all_jolux_classes


def list_jolux_props():

    all_jolux_properties = set()

    query = """
    PREFIX rdf:   <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
    PREFIX owl:   <http://www.w3.org/2002/07/owl#>
    PREFIX jolux: <http://data.legilux.public.lu/resource/ontology/jolux#>

    SELECT ?prop
    WHERE {
        VALUES ?kind { owl:ObjectProperty owl:DatatypeProperty }
        ?prop rdf:type ?kind .
        FILTER STRSTARTS(STR(?prop), STR(jolux:))
    }
    """

    for row in g.query(query):
        all_jolux_properties.add(row.prop)

    return all_jolux_properties


def list_aligned_elements():

    aligned_classes = {}
    aligned_properties = {}

    with open(BENCHMARK_CSV, encoding="utf-8") as f:
        for row in csv.DictReader(f):

            jolux_uri = URIRef(row["source_uri"].strip())
            eli_uri = URIRef(row["eli_uri"].strip())

            if row["type"].strip() == "class":
                if jolux_uri not in aligned_classes:
                    aligned_classes[jolux_uri] = set()
                aligned_classes[jolux_uri].add(eli_uri)

            if row["type"].strip() == "property":
                if jolux_uri not in aligned_properties:
                    aligned_properties[jolux_uri] = set()
                aligned_properties[jolux_uri].add(eli_uri)

    return aligned_classes, aligned_properties


def list_inherited_elements(aligned, hierarchy):

    inherited_targets = {}
    inherited_anchors = {}

    for anchor in aligned:

        to_visit = [anchor]
        visited = set()

        while to_visit:
            current = to_visit.pop()

            for child in g.subjects(hierarchy, current):

                if not str(child).startswith(JOLUX):
                    continue
                if child in visited or child == anchor:
                    continue

                visited.add(child)
                to_visit.append(child)

                if child in aligned:
                    continue

                if child not in inherited_targets:
                    inherited_targets[child] = set()
                    inherited_anchors[child] = set()

                for eli_target in aligned[anchor]:
                    inherited_targets[child].add(eli_target)
                inherited_anchors[child].add(anchor)

    inherited = {}

    for jolux_uri in inherited_targets:

        eli_targets = inherited_targets[jolux_uri]

        redundant_targets = set()
        for target in eli_targets:
            for parent in eli_g.transitive_objects(target, hierarchy):
                if parent != target:
                    redundant_targets.add(parent)

        specific_targets = set()
        for target in eli_targets:
            if target not in redundant_targets:
                specific_targets.add(target)

        status = "final"
        for target in specific_targets:
            for eli_child in eli_g.subjects(hierarchy, target):
                if str(eli_child).startswith(ELI):
                    status = "refinable"

        targets_list = []
        for target in sorted(specific_targets):
            targets_list.append(short(target))

        anchors_list = []
        for anchor in sorted(inherited_anchors[jolux_uri]):
            anchors_list.append(short(anchor))

        inherited[jolux_uri] = {
            "status": status,
            "inherited_eli_targets": targets_list,
            "inherited_from": anchors_list,
        }

    return inherited


""" METADATA """

def get_metadata(list_entities, desc="entities", extra_fields=None):

    """ Gets the metadata (label and comment) of a list of entities (classes or properties) """

    entities_clean = {}
    entities_text = {}          # {uri: "name label comment"} for TF-IDF / embeddings
    entries = []

    for uri in tqdm(sorted(list_entities), desc=desc, unit="uri"):

        jolux_uri_metadata = f"""
            PREFIX rdfs:  <http://www.w3.org/2000/01/rdf-schema#>

            SELECT (GROUP_CONCAT(DISTINCT STR(?label) ; separator=" | ") AS ?labels)
                   (GROUP_CONCAT(DISTINCT STR(?comment) ; separator=" | ") AS ?comments)
            WHERE {{
                OPTIONAL {{ <{uri}> rdfs:label ?label .     FILTER(LANG(?label) IN ("fr", "")) }}
                OPTIONAL {{ <{uri}> rdfs:comment ?comment . FILTER(LANG(?comment) IN ("fr", "")) }}
            }}
            """
        res = g.query(jolux_uri_metadata)

        for met in res:

            label = str(met["labels"]) if met["labels"] else None
            comment = str(met["comments"]) if met["comments"] else None

            class_clean = clean_name(uri)

            text_parts = [class_clean]
            if label:
                text_parts.append(label)
            if comment:
                text_parts.append(comment)

            entities_clean[uri] = class_clean
            entities_text[uri] = " ".join(text_parts)

            entry = {"uri": str(uri), "name": class_clean, "label": label, "comment": comment}

            if extra_fields is not None and uri in extra_fields:
                for field, value in extra_fields[uri].items():
                    entry[field] = value

            entries.append(entry)

    return entries, entities_clean, entities_text


""" ALIGNED, INHERITED AND MISSING ELEMENTS """

all_classes = list_jolux_classes()
all_properties = list_jolux_props()

aligned_classes, aligned_properties = list_aligned_elements()

for uri in aligned_classes:
    if uri not in all_classes:
        tqdm.write(f"WARNING: {short(uri)} is in the CSV as a class but is not a class in jolux.ttl")

for uri in aligned_properties:
    if uri not in all_properties:
        tqdm.write(f"WARNING: {short(uri)} is in the CSV as a property but is not a property in jolux.ttl")

inherited_classes = list_inherited_elements(aligned_classes, RDFS.subClassOf)
inherited_properties = list_inherited_elements(aligned_properties, RDFS.subPropertyOf)


# --- classes ---
final_classes = set()
refinable_classes = {}
for uri, info in inherited_classes.items():
    if info["status"] == "final":
        final_classes.add(uri)
    else:
        refinable_classes[uri] = info

missing_classes = all_classes - set(aligned_classes) - final_classes

# --- properties ---
final_properties = set()
refinable_properties = {}
for uri, info in inherited_properties.items():
    if info["status"] == "final":
        final_properties.add(uri)
    else:
        refinable_properties[uri] = info

missing_properties = all_properties - set(aligned_properties) - final_properties


# --- ELI targets of the aligned elements, to save them with the metadata ---
aligned_classes_fields = {}
for uri, eli_targets in aligned_classes.items():
    targets_list = []
    for target in sorted(eli_targets):
        targets_list.append(short(target))
    aligned_classes_fields[uri] = {"eli_targets": targets_list}

aligned_properties_fields = {}
for uri, eli_targets in aligned_properties.items():
    targets_list = []
    for target in sorted(eli_targets):
        targets_list.append(short(target))
    aligned_properties_fields[uri] = {"eli_targets": targets_list}


# --- metadata ---
aligned_classes_entries, aligned_classes_clean, aligned_classes_text = get_metadata(aligned_classes, desc="Aligned classes", extra_fields=aligned_classes_fields)
aligned_props_entries, aligned_props_clean, aligned_props_text = get_metadata(aligned_properties, desc="Aligned properties", extra_fields=aligned_properties_fields)

inherited_classes_entries, inherited_classes_clean, inherited_classes_text = get_metadata(inherited_classes, desc="Inherited classes", extra_fields=inherited_classes)
inherited_props_entries, inherited_props_clean, inherited_props_text = get_metadata(inherited_properties, desc="Inherited properties", extra_fields=inherited_properties)

missing_classes_entries, missing_classes_clean, missing_classes_text = get_metadata(missing_classes, desc="Missing classes", extra_fields=refinable_classes)
missing_props_entries, missing_props_clean, missing_props_text = get_metadata(missing_properties, desc="Missing properties", extra_fields=refinable_properties)


# saving in JSON files
with open(RESOURCES / "jolux_alignments.json", "w", encoding="utf-8") as f:
    json.dump({"classes": aligned_classes_entries, "properties": aligned_props_entries},
              f, indent=2, ensure_ascii=False)

with open(RESOURCES / "jolux_inherited_alignments.json", "w", encoding="utf-8") as f:
    json.dump({"classes": inherited_classes_entries, "properties": inherited_props_entries},
              f, indent=2, ensure_ascii=False)

with open(RESOURCES / "jolux_missing_alignments.json", "w", encoding="utf-8") as f:
    json.dump({"classes": missing_classes_entries, "properties": missing_props_entries},
              f, indent=2, ensure_ascii=False)