from pathlib import Path
from rdflib import Graph, Namespace, URIRef
from rdflib.namespace import split_uri
import re
import json
from tqdm import tqdm

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CURRENT_FOLDER = Path(__file__).resolve().parents[0]

ELI_RES = CURRENT_FOLDER / "resources" / "eli_ressources.json"
JOLUX_RES = CURRENT_FOLDER / "resources" / "jolux_missing_alignments.json"
CDM_RES = CURRENT_FOLDER / "resources" / "cdm_ressources.json"