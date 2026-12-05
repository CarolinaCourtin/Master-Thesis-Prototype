import csv
import json
import os
from pathlib import Path
from pathlib import Path
from rdflib import Graph, Namespace
from rdflib.namespace import split_uri

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CURRENT_FOLDER = Path(__file__).resolve().parents[0]

MAPPING_SCORES = CURRENT_FOLDER / "data" / "mapping_scores"
FILTERED_SCORES = CURRENT_FOLDER / "data" / "filtered_scores"
RESOURCES = CURRENT_FOLDER / "data" / "resources"
EVALUATION = CURRENT_FOLDER / "data" / "evaluation"

JOLUX_DATA_DIR = PROJECT_ROOT / "data" / "Fedlex"
FEDLEX_TTL = JOLUX_DATA_DIR / "rdf" / "fedlex_base_data.ttl"

EURLEX_DATA_DIR = PROJECT_ROOT / "data" / "EUR_Lex"
EURLEX_TTL = EURLEX_DATA_DIR / "rdf" / "eurlex_base_data.ttl"

JOLUX_MAPPINGS = RESOURCES / "jolux_alignements_eli_annotated.csv"

K = 5

def find_file(path, filename, ignore_dirs=("complete_translated",)):
    """Search recursively for `filename` under `path`, skipping folders in `ignore_dirs`.
    Returns the full path of the first match, or None if not found."""
    for entry in os.listdir(path):
        full_path = os.path.join(path, entry)
        if os.path.isdir(full_path):
            if entry in ignore_dirs:
                continue  # skip this folder and everything inside it
            result = find_file(full_path, filename, ignore_dirs)
            if result:
                return result
        elif entry == filename:
            return full_path
    return None



def get_non_mapped_jolux():

    g = Graph()
    g.parse(FEDLEX_TTL, format="ttl")

    # Classes and properties present IN THE LOCAL DATABASE ! (not in the complete ontology)
    fedlex_el_class = set()
    fedlex_el_props = set()

    mapped_classes = set()
    mapped_properties = set()

    classes_query = """
    PREFIX owl: <http://www.w3.org/2002/07/owl#>
    PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
    PREFIX dc: <http://purl.org/dc/elements/1.1/>
    PREFIX jolux: <http://data.legilux.public.lu/resource/ontology/jolux#>

    SELECT DISTINCT ?class_uri
    # FROM <http://example.org/graph/switzerland>
    WHERE {
        ?jolux_el a ?class_uri .
        FILTER(STRSTARTS(str(?class_uri), str(jolux:))) 
    }
    """
    properties_query = """
    PREFIX owl: <http://www.w3.org/2002/07/owl#>
    PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
    PREFIX dc: <http://purl.org/dc/elements/1.1/>
    PREFIX jolux: <http://data.legilux.public.lu/resource/ontology/jolux#>

    SELECT DISTINCT ?prop_uri
    # FROM <http://example.org/graph/switzerland>
    WHERE {
        ?jolux_el ?prop_uri ?target .
        FILTER(STRSTARTS(str(?prop_uri), str(jolux:))) 
    }
    """

    classes = g.query(classes_query)
    properties = g.query(properties_query)

    for i in classes:
        fedlex_el_class.add(str(i.class_uri))
    for i in properties:
        fedlex_el_props.add(str(i.prop_uri))

    # Already mapped elements (no need to be mapped now)
    with open(JOLUX_MAPPINGS, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["type"] == "class":
                mapped_classes.add(row["source_uri"])

            if row["type"] == "property":
                mapped_properties.add(row["source_uri"])


    classes_to_map = fedlex_el_class - mapped_classes
    props_to_map = fedlex_el_props - mapped_properties

    return classes_to_map, props_to_map

def get_non_mapped_cdm():

    """
    None of the CDM elements in the ontology are directly mapped to a ELI element
    So we essentially only retrieve the whole set of ressources

    """

    g = Graph()
    g.parse(EURLEX_TTL, format="ttl")

    cdm_classes = set()
    cdm_props = set()

    classes_query = """
    PREFIX owl: <http://www.w3.org/2002/07/owl#>
    PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
    PREFIX dc: <http://purl.org/dc/elements/1.1/>
    PREFIX cdm: <http://publications.europa.eu/ontology/cdm#>

    SELECT DISTINCT ?class_uri
    # FROM <http://example.org/graph/europe>
    WHERE {
        ?el a ?class_uri .
        FILTER(STRSTARTS(str(?class_uri), str(cdm:))) 
    }
    """

    properties_query = """
    PREFIX owl: <http://www.w3.org/2002/07/owl#>
    PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
    PREFIX dc: <http://purl.org/dc/elements/1.1/>
    PREFIX cdm: <http://publications.europa.eu/ontology/cdm#>

    SELECT DISTINCT ?prop_uri
    # FROM <http://example.org/graph/europe>
    WHERE {
        ?el ?prop_uri ?target .
        FILTER(STRSTARTS(str(?prop_uri), str(cdm:))) 
    }
    """

    classes = g.query(classes_query)
    properties = g.query(properties_query)

    for i in classes:
        cdm_classes.add(str(i.class_uri))

    for i in properties:
        cdm_props.add(str(i.prop_uri))

    return cdm_classes, cdm_props


def retrieve_candidates(mapping_scores_files, missing_mappings, k, output_file):
    """
    mapping_scores_files: list of score file names (embedding, fuzzy, ...), searched under MAPPING_SCORES
    missing_mappings: set of jolux/cdm URIs (classes or properties) to find candidates for
    k: number of top candidates to keep from each score file

    For each URI, combines the top-k candidates of every score file.
    """

    missing_uris = set()
    for uri in missing_mappings:
        missing_uris.add(str(uri))

    # One empty list of candidates per missing URI
    candidates = {}
    for uri in missing_uris:
        candidates[uri] = []

    for file_name in mapping_scores_files:
        file_path = find_file(MAPPING_SCORES, file_name)
        if file_path is None:
            print("No mapping file found for the name", file_name)
            continue

        with open(file_path, encoding="utf-8") as f:
            scores = json.load(f)

        scores_by_uri = {}
        for entry in scores:
            scores_by_uri[entry["uri"]] = entry["candidates"]

        # Name of the method = file name without .json
        method = Path(file_name).stem

        for uri in missing_uris:
            if uri not in scores_by_uri:
                continue

            top_k = scores_by_uri[uri][:k]
            for cand in top_k:
                candidates[uri].append({
                    "candidate_uri": cand["candidate_uri"],
                    "score": cand["score"],
                    "method": method,
                })

    filtered_candidates = {}
    for uri, cand_list in candidates.items():
        if len(cand_list) > 0:
            filtered_candidates[uri] = cand_list

    FILTERED_SCORES.mkdir(parents=True, exist_ok=True)
    with open(FILTERED_SCORES / output_file, "w", encoding="utf-8") as f:
        json.dump(filtered_candidates, f, indent=2, ensure_ascii=False)

    return filtered_candidates


# Retrieve Jolux candidates 
missing_classes, missing_props = get_non_mapped_jolux()
retrieve_candidates(
    ["jolux_eli_classes_embedding_matching_results.json",
     "jolux_eli_classes_token_set_matching_results.json"],  
    missing_classes, k=K, output_file="jolux_classes_candidates.json",
)

retrieve_candidates(
    ["jolux_eli_properties_embedding_matching_results.json",
     "jolux_eli_properties_token_set_matching_results.json"],  
    missing_props, k=K, output_file="jolux_properties_candidates.json",
)

# Retrieve CDM candidates
missing_classes, missing_props = get_non_mapped_cdm()
retrieve_candidates(
    ["cdm_eli_classes_embedding_matching_results.json",
     "cdm_eli_classes_token_set_matching_results.json"],  
    missing_classes, k=K, output_file="cdm_classes_candidates.json",
)

retrieve_candidates(
    ["cdm_eli_properties_embedding_matching_results.json",
     "cdm_eli_properties_token_set_matching_results.json"],  
    missing_props, k=K, output_file="cdm_properties_candidates.json",
)