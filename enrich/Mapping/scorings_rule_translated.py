import json
import csv
from pathlib import Path
from mappings import load_resources, translate, fuzzy_mapping, tf_idf_mapping, sentence_embedding_mapping, fuzz
from sentence_transformers import SentenceTransformer
import unicodedata


CURRENT_FOLDER = Path(__file__).resolve().parents[0]
PROJECT_ROOT = Path(__file__).resolve().parents[2]
RESOURCES = CURRENT_FOLDER / "data" / "resources" 
CLEANED_DATASETS = RESOURCES / "cleaned_datasets"

(RESOURCES / "translations").mkdir(exist_ok=True)
RESULTS_FOLDER = "JOLUX_ELI" / "rule_translated"
(CURRENT_FOLDER / "data" / "mapping_scores" / RESULTS_FOLDER).mkdir(exist_ok=True)

ELI_DATASET = CLEANED_DATASETS / "eli_clean.json"
JOLUX_DATASET = CLEANED_DATASETS / "jolux_clean.json"
CDM_DATASET = CLEANED_DATASETS / "cdm_clean.json"


model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2") 


eli_classes, eli_classes_text, eli_properties, eli_properties_text = load_resources(ELI_DATASET)
cdm_classes, cdm_classes_text, cdm_properties, cdm_properties_text = load_resources(CDM_DATASET)
jolux_classes, jolux_classes_text, jolux_properties, jolux_properties_text = load_resources(JOLUX_DATASET)



def normalise(text):

    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return "".join(c for c in text if c.isalnum())


# Translation of the JOLUX details in English
# Rule : if the text is only the name (label = name, no comment), it is a cognate -> no translation
classes_to_translate = {}
for uri, text in jolux_classes_text.items():
    if normalise(text) != normalise(jolux_classes[uri]):
        classes_to_translate[uri] = text

properties_to_translate = {}
for uri, text in jolux_properties_text.items():
    if normalise(text) != normalise(jolux_properties[uri]):
        properties_to_translate[uri] = text

classes_translated = translate(classes_to_translate, RESOURCES / "translations" / "jolux_classes_text_en.json")
properties_translated = translate(properties_to_translate, RESOURCES / "translations" / "jolux_properties_text_en.json")

# translated text if it was translated, original text otherwise
jolux_classes_text_en = {}
for uri, text in jolux_classes_text.items():
    jolux_classes_text_en[uri] = classes_translated.get(uri, text)

jolux_properties_text_en = {}
for uri, text in jolux_properties_text.items():
    jolux_properties_text_en[uri] = properties_translated.get(uri, text)



# MAPPING SCORES JOLUX - ELI
# MAPPING SCORES JOLUX - ELI
fuzzy_mapping(jolux_classes, eli_classes, f"{RESULTS_FOLDER}/jolux_eli_classes_token_set_matching_results.json", method=fuzz.token_set_ratio, limit=None, cutoff=None)
fuzzy_mapping(jolux_properties, eli_properties, f"{RESULTS_FOLDER}/jolux_eli_properties_token_set_matching_results.json", method=fuzz.token_set_ratio, limit=None, cutoff=None)

tf_idf_mapping(jolux_classes_text_en, eli_classes_text, results_file=f"{RESULTS_FOLDER}/jolux_eli_classes_tfidf_matching_results.json", limit=None, cutoff=None)
tf_idf_mapping(jolux_properties_text_en, eli_properties_text, results_file=f"{RESULTS_FOLDER}/jolux_eli_properties_tfidf_matching_results.json", limit=None, cutoff=None)

sentence_embedding_mapping(jolux_classes_text_en, eli_classes_text, f"{RESULTS_FOLDER}/jolux_eli_classes_embedding_matching_results.json", model=model, limit=None, cutoff=None)
sentence_embedding_mapping(jolux_properties_text_en, eli_properties_text, f"{RESULTS_FOLDER}/jolux_eli_properties_embedding_matching_results.json", model=model, limit=None, cutoff=None)