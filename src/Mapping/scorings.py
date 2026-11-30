import json 
from mappings import load_resources, translate, fuzzy_mapping, tf_idf_mapping, sentence_embedding_mapping, fuzz, CURRENT_FOLDER, PROJECT_ROOT
from sentence_transformers import SentenceTransformer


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