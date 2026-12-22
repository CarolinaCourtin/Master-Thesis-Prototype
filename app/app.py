import json
import os
from pathlib import Path
import requests
from dotenv import load_dotenv
from flask import Flask, render_template, request
from SPARQLWrapper import SPARQLWrapper, JSON

CURRENT_FOLDER = Path(__file__).resolve().parent
PROJECT_ROOT = CURRENT_FOLDER.parent


Q1 = CURRENT_FOLDER / "queries" / "Q1.rq"
Q2 = CURRENT_FOLDER / "queries" / "Q2.rq"  

# change
# Q3 = QUERY_FOLDER / "Q3_EUROVOC.rq"

DESCRIPTIONS = CURRENT_FOLDER / "laws_descriptions.json"


# change the Mapping fodler if renamed !!
ALIGNMENTS_VOCAB = PROJECT_ROOT / "enrich" / "Mapping" / "data" / "alignments" / "vocabulary_alignment.json" 


load_dotenv(PROJECT_ROOT / ".env")

GRAPHDB_URL = os.getenv("GRAPHDB_URL", "http://localhost:7200")
GRAPHDB_REPOSITORY = os.getenv("GRAPHDB_REPOSITORY")
graphdb = SPARQLWrapper(f"{GRAPHDB_URL}/repositories/{GRAPHDB_REPOSITORY}")
graphdb.setReturnFormat(JSON)

GRAPH_SWITZERLAND = "http://example.org/graph/switzerland"
GRAPH_EUROPE = "http://example.org/graph/europe"

OLLAMA_ENDPOINT = os.getenv("OLLAMA_ENDPOINT")
OLLAMA_MODEL = "ministral-3:3b"


# RETRIEVE INFOS FOR A LAW

def prepare_query(query_file, uri, graph):

    """Reads a rq file and replaces the placeholders with the real values """

    query = query_file.read_text(encoding="utf-8")
    query = query.replace("LAW_URI", uri)
    query = query.replace("TARGET_GRAPH", graph)
    return query


def run_query(query):

    """Sends a query to GraphDB and returns the list of result rows """

    graphdb.setQuery(query)
    results = graphdb.query().convert()
    return results["results"]["bindings"]


def get_value(row, name):

    """ Returns the value of one column in a row.
    If the column is missing (OPTIONAL found nothing), returns None """
    if name in row:
        return row[name]["value"]
    return None


def get_law_info(uri):

    """ Runs Q1 and Q2 for a law and returns all its information in one dict """

    image = None 

    target_graph = None

    if "fedlex.data.admin.ch" in uri:
        target_graph = GRAPH_SWITZERLAND
        image = "fedlex.png"
    elif "europa.eu" in uri:
        target_graph = GRAPH_EUROPE
        image = "eurlex.png"
    else:
        return None, None

    law = {
        "uri": uri,
        "base_infos": {},
        "consolidations": [],
    }

    # Run Q1
    rows = run_query(prepare_query(Q1, uri, target_graph))

    if len(rows) == 0:
        return None, None         # the law is not in the database

    first_row = rows[0]   
    law["base_infos"] = {
        "title": get_value(first_row, "title"),
        "entry_into_force": get_value(first_row, "entry_into_force"),
        "publication": get_value(first_row, "publication"),
        "languages": get_value(first_row, "languages"),
        "formats": translate_formats(get_value(first_row, "formats")),
    }

    # Run Q2
    rows = run_query(prepare_query(Q2, uri, target_graph))

    for row in rows:
        consolidation = {
            "consolidation": get_value(row, "consolidation"),
            "title": get_value(row, "title"),
            "version_date": get_value(row, "version_date"),
            "publication_dates": get_value(row, "publication_dates"),
            "end_dates": get_value(row, "end_dates"),
            "entry_into_force_dates": get_value(row, "entry_into_force_dates"),
            "document_dates": get_value(row, "document_dates"),
            "languages": get_value(row, "languages"),
            "formats": translate_formats(get_value(row, "formats")),
        }
        law["consolidations"].append(consolidation)

    return law, image


# GENERATE DESCRIOPTION FOR A LAW

def generate_description(law_info):

    """ Returns a French description of the law based on an LLM """

    uri = law_info["uri"]

    # Check if the description exists already 
    if os.path.exists(DESCRIPTIONS):
        with open(DESCRIPTIONS, encoding="utf-8") as f:
            descriptions = json.load(f)
    else:
        descriptions = {}

    if uri in descriptions:
        return descriptions[uri]

    # Turn the dict into text, so it can be added to the prompt
    law_as_json = json.dumps(law_info, ensure_ascii=False, indent=2)

    prompt = (
        "Voici les métadonnées d'un acte juridique et de ses versions consolidées, au format JSON.\n"
        "Rédige un paragraphe de présentation en français, de 3 à 5 phrases.\n"
        "N'utilise QUE les informations du JSON. N'invente aucune information.\n"
        + law_as_json
    )

    # Ask the model
    try:
        response = requests.post(
            OLLAMA_ENDPOINT,
            json={
                "model": OLLAMA_MODEL,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0.2},
            },
            timeout=300,   # stop waiting after 5 minutes
        )
        response.raise_for_status()
    except requests.RequestException as e:
        print("Ollama error:", e)
        return None

    description = response.json()["response"].strip()

    # Save it

    descriptions[uri] = description
    text = json.dumps(descriptions, ensure_ascii=False, indent=2)
    DESCRIPTIONS.write_text(text, encoding="utf-8")

    return description

# GET THE PROPER METADATA FROM MAPPED VOCABULARY 

def translate_formats(text):

    """ Translates a list of formats from the query into short ELI names """
    
    with open(ALIGNMENTS_VOCAB, encoding="utf-8") as f:
        VOCABULARY = json.load(f)

    if not text:
        return text

    formats = VOCABULARY["format"]
    result = []

    for value in text.split(","):
        value = value.strip()
        if value == "":
            continue

        # Find the ELI value
        eli_value = None
        for item in formats["eli_values"]:
            if item["eli_value"] == value:
                eli_value = value
        if eli_value is None:
            for mapping in formats["mappings"]:
                if mapping["source_value"].lower() == value.lower():
                    eli_value = mapping["eli_value"]

        # Choose the text to shorten : the label if found one, otherwise the raw value
        name = value
        for item in formats["eli_values"]:
            if item["eli_value"] == eli_value:
                name = item["label_en"]          # cases like "application/pdf"

        # Keep only the end in capitla letters
        name = name.rstrip("/").split("/")[-1]
        name = name.split("#")[-1]
        name = name.upper()

        # Add it once only (pdf-a and pdf both become PDF)
        if name not in result:
            result.append(name)

    return ", ".join(result)


# MAIN APP

app = Flask(__name__)

@app.route("/")
def index():
    return render_template("carousel.html")

@app.route("/law-search")
def law_search():
    return render_template("law-search.html")

@app.route("/law-search/result")
def result():

    uri = request.args.get("uri", "")
    uri = uri.strip()  

    if uri == "":
        return render_template("law-search.html")
    else:

        infos, image = get_law_info(uri)
        if infos is None:
            return render_template("law-search.html", error="Aucune loi n'a été trouvée pour cette URI.")

        description = generate_description(infos)
        if description is None:
            description = "La description n'a pas pu être générée."

    return render_template("result.html", infos=infos, description=description, image=image)

@app.route("/eurovoc")
def eurovoc():
    return render_template("eurovoc.html")


@app.route("/articles")
def articles():
    return render_template("articles.html")


if __name__ == "__main__":
    app.run(debug=True)