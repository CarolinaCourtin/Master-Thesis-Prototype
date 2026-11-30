import json 
from mappings import load_resources, translate, fuzzy_mapping, tf_idf_mapping, sentence_embedding_mapping, fuzz, CURRENT_FOLDER, PROJECT_ROOT
from sentence_transformers import SentenceTransformer
import csv


model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2") 

RESOURCES = CURRENT_FOLDER / "data" / "resources" 

def check_dataset(ontology_resources_file, log_file):

    classes = {}
    properties = {}

    missing_labels = []
    missing_comments = []
    missing_both = []
    duplicates = []

    logs = {
        "classes": {
            "duplicate": [],
            "missing_label": [],
            "missing_comment": [],
            "missing_both": [],
        },
        "properties": {
            "duplicate": [],
            "missing_label": [],
            "missing_comment": [],
            "missing_both": [],
        },
    }

    with open(ontology_resources_file, encoding="utf-8") as f:
        data = json.load(f)

    # Classes
    for element in data["classes"]:
        uri = element["uri"]


        # duplicates 
        if uri in classes:
            if uri not in duplicates:
                logs["classes"]["duplicate"].append({**classes[uri]})
            duplicates.append(uri)
            logs["classes"]["duplicate"].append({**element})
            continue
        classes[uri] = element

        # missing label / comment
        label_missing = element["label"] is None or element["label"].strip() == ""
        comment_missing = element["comment"] is None or element["comment"].strip() == ""

        if label_missing and comment_missing:
            missing_both.append(uri)
            logs["classes"]["missing_both"].append({**element})

        elif label_missing:
            missing_labels.append(uri)
            logs["classes"]["missing_label"].append({**element})

        elif comment_missing:
            missing_comments.append(uri)
            logs["classes"]["missing_comment"].append({**element})

    # Properties
    for element in data["properties"]:
        uri = element["uri"]

        # duplicates
        if uri in properties:
            if uri not in duplicates:
                logs["properties"]["duplicate"].append({**properties[uri]})
            duplicates.append(uri)
            logs["properties"]["duplicate"].append({**element})
            continue
        properties[uri] = element

        # missing label / comment
        label_missing = element["label"] is None or element["label"].strip() == ""
        comment_missing = element["comment"] is None or element["comment"].strip() == ""

        if label_missing and comment_missing:
            missing_both.append(uri)
            logs["properties"]["missing_both"].append({**element})

        elif label_missing:
            missing_labels.append(uri)
            logs["properties"]["missing_label"].append({**element})

        elif comment_missing:
            missing_comments.append(uri)
            logs["properties"]["missing_comment"].append({**element})


    # Printing
    print(f"Found {len(classes)} unique classes and {len(properties)} unique properties")
    print(f"Duplicates: {len(duplicates)} \n")

    for uri in duplicates:
        print("duplicate :", uri)

    print(f"\nMissing labels: {len(missing_labels)} \n")

    for uri in missing_labels:
        print("element with missing label :", uri)

    print(f"\nMissing comments: {len(missing_comments)}")
    print("(see the log file for the full list)")

    print(f"\nMissing label AND comment: {len(missing_both)} \n")

    for uri in missing_both:
        print("element with missing label and comment :", uri)

    with open(log_file, "w", encoding="utf-8") as f:
        json.dump(logs, f, ensure_ascii=False, indent=4)

    print(f"\nDetails written to {log_file}")

    return classes, properties, duplicates, missing_labels, missing_comments, missing_both


def build_dataset(ontology_resources_file, duplicates_removed_file, ontology_logs_file, benchmark, output_file):

    with open(ontology_resources_file, encoding="utf-8") as f:
        data = json.load(f)

    # every uri that appears in a benchmark (all columns except "type")
    benchmark_uris = []
    with open(benchmark, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            for column, value in row.items():
                if column != "type":
                    benchmark_uris.append(value)

    kept_for_benchmark = []

    # duplicates chosen by hand
    with open(duplicates_removed_file, encoding="utf-8") as f:
        removed = json.load(f)

    # elements without label AND comment, taken from the logs of check_dataset
    with open(ontology_logs_file, encoding="utf-8") as f:
        logs = json.load(f)

    missing_both = logs["classes"]["missing_both"] + logs["properties"]["missing_both"]

    clean_data = {
        "classes": [],
        "properties": [],
    }

    removed_found = []
    removed_missing_both = []
    removed_wrong_properties = []

    # classes
    for element in data["classes"]:

        # compare the FULL element (uri + name + label + comment), not only the uri :
        # duplicates share the same uri, and we only want to remove the chosen version

        if element in removed:
            removed_found.append(element)
            continue

        if element in missing_both:
            # never remove an element that is part of the benchmark
            if element["uri"] in benchmark_uris:
                kept_for_benchmark.append(element)

            else:
                removed_missing_both.append(element)
                continue

        clean_data["classes"].append(element)

    # properties

    # SPECIFIC CASE : this JOLUX element appears as both a class and a property, we remove manually the wrong answer (property)
    wrong_properties = [
        "http://data.legilux.public.lu/resource/ontology/jolux#EUTextSubjectTheme",
    ]

    for element in data["properties"]:

        if element["uri"] in wrong_properties:
            removed_wrong_properties.append(element)
            continue

        if element in removed:

            removed_found.append(element)
            continue

        if element in missing_both:

            if element["uri"] in benchmark_uris:
                kept_for_benchmark.append(element)

            else:
                removed_missing_both.append(element)
                continue

        clean_data["properties"].append(element)

    print(f"===== {ontology_resources_file} =====")
    print(f"Classes    : {len(data['classes'])} -> {len(clean_data['classes'])}")
    print(f"Properties : {len(data['properties'])} -> {len(clean_data['properties'])}")
    print(f"Removed (duplicates)          : {len(removed_found)}")
    print(f"Removed (no label, no comment): {len(removed_missing_both)}")
    for element in removed_missing_both:
        print("   no label, no comment :", element["uri"])
    print(f"Kept because in benchmark     : {len(kept_for_benchmark)}")
    for element in kept_for_benchmark:
        print("   kept (benchmark)     :", element["uri"])


    # Checks every benchmark uri of this ontology is still there 8ELI)
    clean_uris = []
    for element in clean_data["classes"] + clean_data["properties"]:
        clean_uris.append(element["uri"])
    all_uris = []
    for element in data["classes"] + data["properties"]:
        all_uris.append(element["uri"])

    for uri in benchmark_uris:
        if uri in all_uris and uri not in clean_uris:
            print("WARNING: benchmark uri removed from the dataset :", uri)


    # An element of the removal list whose uri exists in this ontology but that was not removed means its text doesn't match exactly (manual copy/paste difference)
    all_uris = []
    for element in data["classes"] + data["properties"]:
        all_uris.append(element["uri"])

    for element in removed:
        if element["uri"] in all_uris and element not in removed_found:
            print("WARNING: in the removal list but not matched exactly :", element["uri"])


    # Remaining duplicates
    seen_uris = []
    remaining_duplicates = []
    for element in clean_data["classes"] + clean_data["properties"]:
        if element["uri"] in seen_uris:
            remaining_duplicates.append(element["uri"])
        seen_uris.append(element["uri"])

    if remaining_duplicates:
        print(f"WARNING: {len(remaining_duplicates)} duplicated uris are still in the dataset:")
        for uri in remaining_duplicates:
            print("   still duplicated :", uri)
    else:
        print("No duplicated uris left.")

    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(clean_data, f, ensure_ascii=False, indent=4)

    print(f"Clean dataset written to {output_file}\n")

    return clean_data


# --- BUILDING THE DATASETS --- 

JOLUX_BENCHMARK = RESOURCES / "jolux_alignements_eli.csv"

JOLUX_RESOURCES = RESOURCES / "jolux_ressources.json"
ELI_RESOURCES = RESOURCES / "eli_ressources.json"
CDM_RESOURCES = RESOURCES / "cdm_ressources.json"

REMOVED_DUPLICATES = RESOURCES / "removed_duplicates.json"

JOLUX_LOGS = RESOURCES / "data_logs_jolux.json"
ELI_LOGS = RESOURCES / "data_logs_eli.json"
CDM_LOGS = RESOURCES / "data_logs_cdm.json"

(RESOURCES / "cleaned_datasets").mkdir(exist_ok=True)

JOLUX_DATASET_CLEAN = RESOURCES / "cleaned_datasets" / "jolux_clean.json"
ELI_DATASET_CLEAN = RESOURCES / "cleaned_datasets" / "eli_clean.json"
CDM_DATASET_CLEAN = RESOURCES / "cleaned_datasets" / "cdm_clean.json"

build_dataset(JOLUX_RESOURCES, REMOVED_DUPLICATES, JOLUX_LOGS, JOLUX_BENCHMARK, JOLUX_DATASET_CLEAN)

# We dont want to delete any more ELI element, but the logs show that ELI only has one duplicate (no missing comment + label)
# so we can run that function without removing too many things 
# The function will actually only return the set of ELI elements minus the duplicate 
build_dataset(ELI_RESOURCES, REMOVED_DUPLICATES, ELI_LOGS, JOLUX_BENCHMARK, ELI_DATASET_CLEAN)

build_dataset(CDM_RESOURCES, REMOVED_DUPLICATES, CDM_LOGS, JOLUX_BENCHMARK, CDM_DATASET_CLEAN)



'''

eli_classes, eli_classes_text, eli_properties, eli_properties_text = load_resources("eli_ressources.json")
cdm_classes, cdm_classes_text, cdm_properties, cdm_properties_text = load_resources("cdm_ressources.json")
jolux_classes, jolux_classes_text, jolux_properties, jolux_properties_text = load_resources("jolux_missing_alignments.json")


# Translation of the JOLUX details in English to use them in TF-IDF and LLM
jolux_classes_text_en = translate(jolux_classes_text, "jolux_classes_text_en.json")
jolux_properties_text_en = translate(jolux_properties_text, "jolux_properties_text_en.json")


# --- mapping score between CDM and ELI resources ---
fuzzy_mapping(cdm_classes, eli_classes, "cdm_eli_classes_token_set_matching_results.json", method=fuzz.token_set_ratio, limit=None, cutoff=None)
fuzzy_mapping(cdm_properties, eli_properties, "cdm_eli_properties_token_set_matching_results.json", method=fuzz.token_set_ratio, limit=None, cutoff=None)

tf_idf_mapping(cdm_classes_text, eli_classes_text, results_file="cdm_eli_classes_tfidf_matching_results.json", limit=None, cutoff=None)
tf_idf_mapping(cdm_properties_text, eli_properties_text, results_file="cdm_eli_properties_tfidf_matching_results.json", limit=None, cutoff=None)

sentence_embedding_mapping(cdm_classes_text, eli_classes_text,"cdm_eli_classes_embedding_matching_results.json", model=model, limit=None, cutoff=None)
sentence_embedding_mapping(cdm_properties_text, eli_properties_text,"cdm_eli_properties_embedding_matching_results.json", model=model, limit=None, cutoff=None)


# --- mapping scores between JOLUX and ELI resources ---
fuzzy_mapping(jolux_classes, eli_classes, "jolux_eli_classes_token_set_matching_results.json", method=fuzz.token_set_ratio, limit=None, cutoff=None)
fuzzy_mapping(jolux_properties, eli_properties, "jolux_eli_properties_token_set_matching_results.json", method=fuzz.token_set_ratio, limit=None, cutoff=None)

tf_idf_mapping(jolux_classes_text_en, eli_classes_text, results_file="jolux_eli_classes_tfidf_matching_results.json", limit=None, cutoff=None)
tf_idf_mapping(jolux_properties_text_en, eli_properties_text, results_file="jolux_eli_properties_tfidf_matching_results.json", limit=None, cutoff=None)

sentence_embedding_mapping(jolux_classes_text_en, eli_classes_text,"jolux_eli_classes_embedding_matching_results.json", model=model, limit=None, cutoff=None)
sentence_embedding_mapping(jolux_properties_text_en, eli_properties_text,"jolux_eli_properties_embedding_matching_results.json", model=model, limit=None, cutoff=None)

'''