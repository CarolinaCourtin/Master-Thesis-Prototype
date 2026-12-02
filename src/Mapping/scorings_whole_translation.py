import json
import csv
from pathlib import Path
from mappings import load_resources, translate, fuzzy_mapping, tf_idf_mapping, sentence_embedding_mapping, fuzz
from sentence_transformers import SentenceTransformer

CURRENT_FOLDER = Path(__file__).resolve().parents[0]
PROJECT_ROOT = Path(__file__).resolve().parents[2]
RESOURCES = CURRENT_FOLDER / "data" / "resources" 
CLEANED_DATASETS = RESOURCES / "cleaned_datasets"

(RESOURCES / "translations").mkdir(exist_ok=True)

RESULTS_FOLDER_CDM = "CDM_ELI"
RESULTS_FOLDER_JOLUX = "JOLUX_ELI" / "complete_translated"

(CURRENT_FOLDER / "data" / "mapping_scores" / RESULTS_FOLDER_CDM).mkdir(exist_ok=True)
(CURRENT_FOLDER / "data" / "mapping_scores" / RESULTS_FOLDER_JOLUX).mkdir(exist_ok=True)

ELI_DATASET = CLEANED_DATASETS / "eli_clean.json"
JOLUX_DATASET = CLEANED_DATASETS / "jolux_clean.json"
CDM_DATASET = CLEANED_DATASETS / "cdm_clean.json"


model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2") 


eli_classes, eli_classes_text, eli_properties, eli_properties_text = load_resources(ELI_DATASET)
cdm_classes, cdm_classes_text, cdm_properties, cdm_properties_text = load_resources(CDM_DATASET)
jolux_classes, jolux_classes_text, jolux_properties, jolux_properties_text = load_resources(JOLUX_DATASET)


# Translation of the JOLUX details in English to use them in TF-IDF and LLM (the JOLUX ontology is only available in french)
jolux_classes_text_en = translate(jolux_classes_text, RESOURCES / "translations" / "jolux_classes_text_en.json")
jolux_properties_text_en = translate(jolux_properties_text, RESOURCES / "translations" / "jolux_properties_text_en.json")


# MAPPING SCORES CDM - ELI
fuzzy_mapping(cdm_classes, eli_classes, {RESULTS_FOLDER_CDM}/"cdm_eli_classes_token_set_matching_results.json", method=fuzz.token_set_ratio, limit=None, cutoff=None)
fuzzy_mapping(cdm_properties, eli_properties, {RESULTS_FOLDER_CDM}/"cdm_eli_properties_token_set_matching_results.json", method=fuzz.token_set_ratio, limit=None, cutoff=None)

tf_idf_mapping(cdm_classes_text, eli_classes_text, results_file={RESULTS_FOLDER_CDM}/"cdm_eli_classes_tfidf_matching_results.json", limit=None, cutoff=None)
tf_idf_mapping(cdm_properties_text, eli_properties_text, results_file={RESULTS_FOLDER_CDM}/"cdm_eli_properties_tfidf_matching_results.json", limit=None, cutoff=None)

sentence_embedding_mapping(cdm_classes_text, eli_classes_text,{RESULTS_FOLDER_CDM}/"cdm_eli_classes_embedding_matching_results.json", model=model, limit=None, cutoff=None)
sentence_embedding_mapping(cdm_properties_text, eli_properties_text,{RESULTS_FOLDER_CDM}/"cdm_eli_properties_embedding_matching_results.json", model=model, limit=None, cutoff=None)


# MAPPING SCORES JOLUX - ELI
fuzzy_mapping(jolux_classes, eli_classes, {RESULTS_FOLDER_JOLUX}/"jolux_eli_classes_token_set_matching_results.json", method=fuzz.token_set_ratio, limit=None, cutoff=None)
fuzzy_mapping(jolux_properties, eli_properties, {RESULTS_FOLDER_JOLUX}/"jolux_eli_properties_token_set_matching_results.json", method=fuzz.token_set_ratio, limit=None, cutoff=None)

tf_idf_mapping(jolux_classes_text_en, eli_classes_text, results_file={RESULTS_FOLDER_JOLUX}/"jolux_eli_classes_tfidf_matching_results.json", limit=None, cutoff=None)
tf_idf_mapping(jolux_properties_text_en, eli_properties_text, results_file={RESULTS_FOLDER_JOLUX}/"jolux_eli_properties_tfidf_matching_results.json", limit=None, cutoff=None)

sentence_embedding_mapping(jolux_classes_text_en, eli_classes_text,{RESULTS_FOLDER_JOLUX}/"jolux_eli_classes_embedding_matching_results.json", model=model, limit=None, cutoff=None)
sentence_embedding_mapping(jolux_properties_text_en, eli_properties_text,{RESULTS_FOLDER_JOLUX}/"jolux_eli_properties_embedding_matching_results.json", model=model, limit=None, cutoff=None)