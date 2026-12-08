import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
import requests
from rdflib import Graph, URIRef, Namespace
from rdflib.namespace import RDF
from SPARQLWrapper import SPARQLWrapper, JSON


#  Retrieves the French XML version of each Fedlex act, stores the files, and uses
#  them to complete the base graph with the articles missing from the Fedlex KG.
#  The french version of the law is used for adding the articles only. Other laws
#  in different languages are still available through the RDF DB. 


PROJECT_ROOT = Path(__file__).resolve().parents[2]
CURRENT_FOLDER = Path(__file__).resolve().parents[0]

JSON_FOLDER = CURRENT_FOLDER / "json"
TTL_FOLDER = CURRENT_FOLDER / "ttl"

JSON_FOLDER.mkdir(parents=True, exist_ok=True)
TTL_FOLDER.mkdir(parents=True, exist_ok=True)

LAWS_JSON = JSON_FOLDER / "fedlex_laws.json"
XML_LAWS_DIR = CURRENT_FOLDER / "XML_Fedlex_laws"
XML_LOG_JSON = XML_LAWS_DIR / "download_log.json"

# Manual list of repealed articles ("abrogés") per law, checked against the official CC page.
# Repealed articles are kept in the graph, as in Fedlex: this list only records their status.
ABROGES_JSON = JSON_FOLDER / "fedlex_articles_abroges.json"

# French text of every article, keyed by law and article id (same URIs as in the enriched graph)
ARTICLES_TEXT_JSON = JSON_FOLDER / "fedlex_articles_text.json"

BASE_FEDLEX_TTL = TTL_FOLDER / "fedlex_base_data.ttl"
ENRICHED_FEDLEX_TTL = TTL_FOLDER / "fedlex_data_enriched_articles.ttl"

XML_LAWS_DIR.mkdir(parents=True, exist_ok=True)

ENDPOINT = "https://fedlex.data.admin.ch/sparqlendpoint"

JOLUX = Namespace("http://data.legilux.public.lu/resource/ontology/jolux#")
AKN_NAMESPACE = "http://docs.oasis-open.org/legaldocml/ns/akn/3.0"
AKN = {"akn": AKN_NAMESPACE}
FEDLEX_BASE = "https://fedlex.data.admin.ch"


def get_french_xml():

    
    #  For each law listed in fedlex_laws.json 8OC version) we follow 
    #  the Fedlex KG (act -> expression -> manifestation -> file) to 
    #  find the French XML file and download it locally 


    with open(LAWS_JSON, encoding="utf-8") as f:
        laws = json.load(f)

    if XML_LOG_JSON.exists():
        with open(XML_LOG_JSON, encoding="utf-8") as f:
            log = json.load(f)
    else:
        log = {}

    try:

        for key, law in laws.items():
            oc = law.get("oc")
            if not oc:
                log[key] = {"status": "no OC uri"}
                continue

            if key in log:
                print(f"{key} : already handled ({log[key]['status']}), skipped")
                continue

            query = f"""
            PREFIX jolux: <http://data.legilux.public.lu/resource/ontology/jolux#>
            SELECT ?url WHERE {{
                <{oc}> jolux:isRealizedBy ?expression .
                ?expression jolux:isEmbodiedBy ?manifestation .
                ?manifestation jolux:isExemplifiedBy ?url .
            }}
            """
            sparql = SPARQLWrapper(ENDPOINT)
            sparql.setQuery(query)
            sparql.setReturnFormat(JSON)
            results = sparql.query().convert()
            rows = results["results"]["bindings"]


            # Listing all the available manifestation of the current law (all languages and formats)
            urls = []
            for row in rows:
                urls.append(row["url"]["value"])

            # Keep only the french version by looking at the manifestation's URL
            xml_urls = []
            for url in urls:
                if "/fr/xml/" in url:
                    xml_urls.append(url)


            # If the french + XML version of the law is not available, log the available french version (but don't download it)
            if not xml_urls:

                fr_available_files = []
                for url in urls:
                    if "/fr/" in url:
                        fr_available_files.append(url)

                log[key] = {
                    "status": "no french XML found",
                    "oc": oc,
                    "french_files_available": fr_available_files,
                }
                print(f"{key} : no French XML found")
                continue

            url = xml_urls[0]
            response = requests.get(url) # Download XML

            if response.status_code == 200:
                path = XML_LAWS_DIR / f"{key}_fr.xml"
                path.write_bytes(response.content)
                log[key] = {"status": "downloaded", "oc": oc, "url": url, "file": str(path)}
                print(f"{key} : downloaded")
            else:
                log[key] = {"status": f"download failed ({response.status_code})", "oc": oc, "url": url}
                print(f"{key} : download failed ({response.status_code})")

    finally:
        with open(XML_LOG_JSON, "w", encoding="utf-8") as f:
            json.dump(log, f, indent=2, ensure_ascii=False)



# Fedlex identifiers for articles

# The XML eIds separate the article number from its letter suffix with underscores
# (art_12_a, art_12_a_bis), while the Fedlex KG writes them together (art_12a).
# All the letters that follow the number are glued to it: art_12_a_bis -> art_12abis.
ARTICLE_EID = re.compile(r"^art_[0-9a-z_]+$")
ARTICLE_RANGE = re.compile(r"^art_(\d+)_(\d+)$")   # "Art. 7 à 10" -> art_7_10


def to_fedlex_id(eid):
    number_and_suffix = eid[len("art_"):]
    return "art_" + re.sub(r"_(?=[a-z])", "", number_and_suffix)


def expand_range(article_id):

    #  Repealed articles are sometimes grouped in one XML element ("Art. 7 à 10",
    #  "Art. 12 et 13" -> art_7_10, art_12_13). Returns the individual articles
    #  of the group, or the article itself when it is not a group.

    match = ARTICLE_RANGE.match(article_id)
    if not match:
        return [article_id]
    first, last = int(match.group(1)), int(match.group(2))
    return [f"art_{n}" for n in range(first, last + 1)]


def load_abroges():

    #  Reads the manual list of repealed articles and returns, for each law key,
    #  the set of individual repealed article ids (groups are split).

    if not ABROGES_JSON.exists():
        print(f"{ABROGES_JSON.name} not found, repealed articles not reported")
        return {}

    with open(ABROGES_JSON, encoding="utf-8") as f:
        data = json.load(f)

    repealed = {}
    for key, law in data.items():
        ids = set()
        for article_id in law.get("abroges", []):
            ids.update(expand_range(to_fedlex_id(article_id)))
        repealed[key] = ids
    return repealed


def law_key_from_file(xml_file):

    #  Law key from the XML file name: nlpd_fr.xml -> nlpd, LeID.xml -> LeID

    law_key = xml_file.stem
    if law_key.endswith("_fr"):
        law_key = law_key[:-len("_fr")]
    return law_key


def law_parent_uri(root):

    #  URI the articles of an XML file are attached to: the CC version of the law
    #  (ConsolidationAbstract), or the FGA text for laws not yet in force.
    #  Returns (parent_uri, xml_uri), parent_uri is None for an unexpected URI.

    xml_uri = root.find(".//akn:FRBRWork/akn:FRBRuri", AKN).get("value")

    # Some XML files give a relative URI ("/eli/...")
    if xml_uri.startswith("/eli/"):
        xml_uri = FEDLEX_BASE + xml_uri

    # Remove a trailing date
    law_uri = re.sub(r"/\d{8}$", "", xml_uri)

    # Laws in force: articles are attached to the CC version
    if "/eli/oc/" in law_uri:
        return law_uri.replace("/eli/oc/", "/eli/cc/"), xml_uri
    if "/eli/cc/" in law_uri:
        return law_uri, xml_uri
    # Laws adopted but not yet in force (no CC yet): attach to the FGA text
    if "/eli/fga/" in law_uri:
        return law_uri, xml_uri
    return None, xml_uri


def add_missing_articles():


    #  Reads every XML file, finds the top-level articles of each act and adds
    #  the ones missing from the base graph, linked to the CC version of the law.
    #  Grouped articles (art_7_10) are split into individual articles (art_7 ... art_10).
    #  Repealed articles are kept, like in Fedlex; ABROGES_JSON only records them.
    #  The result (base data + added articles) is saved in a separate TTL file.


    g = Graph()
    g.parse(BASE_FEDLEX_TTL, format="turtle")
    triples_before = len(g)

    abroges = load_abroges()

    # Articles already in the graph
    existing_articles = set()
    for subdivision in g.subjects(JOLUX.legalResourceSubdivisionIsPartOf, None):
        existing_articles.add(str(subdivision))

    for xml_file in sorted(XML_LAWS_DIR.glob("*.xml")):

        law_key = law_key_from_file(xml_file)
        repealed = abroges.get(law_key, set())

        root = ET.parse(xml_file).getroot()
        parent_uri, xml_uri = law_parent_uri(root)
        if parent_uri is None:
            print(f"{xml_file.name} : unexpected URI {xml_uri}, skipped")
            continue

        base_law_uri = URIRef(parent_uri)

        found = 0
        added = 0
        law_articles = set()

        for article in root.iter(f"{{{AKN_NAMESPACE}}}article"):
            eid = article.get("eId")
            if not eid or not ARTICLE_EID.match(eid):
                continue

            # One XML element can hold several articles (art_7_10 -> art_7, art_8, art_9, art_10)
            for fedlex_eid in expand_range(to_fedlex_id(eid)):
                found += 1
                law_articles.add(fedlex_eid)

                art = URIRef(f"{parent_uri}/{fedlex_eid}")

                if str(art) in existing_articles:
                    continue

                g.add((art, RDF.type, JOLUX.LegalResourceSubdivision))
                g.add((art, JOLUX.legalResourceSubdivisionIsPartOf, base_law_uri))
                g.add((art, JOLUX.legalResourceSubdivisionType, URIRef("https://fedlex.data.admin.ch/vocabulary/subdivision-type/art")))

                existing_articles.add(str(art))
                added += 1

        # Repealed articles of the JSON that the XML does not contain (probably a typo in the JSON)
        not_in_xml = sorted(repealed - law_articles)
        if not_in_xml:
            print(f"  warning: {law_key} repealed articles not found in the XML: {not_in_xml}")

        print(f"{xml_file.name} : {found} articles in XML (of which {len(repealed & law_articles)} repealed), "
              f"{found - added} already in Fedlex, {added} added")

    g.serialize(ENRICHED_FEDLEX_TTL, format="turtle")
    print(f"\nSaved {len(g)} triples to {ENRICHED_FEDLEX_TTL} "
          f"({triples_before} base + {len(g) - triples_before} new)")


# Article texts

# Elements that start a new line in the article text (paragraphs, list items, table rows...)
BLOCK_TAGS = {"paragraph", "subparagraph", "content", "p", "blockList", "listIntroduction",
              "listWrapUp", "item", "list", "intro", "wrapUp", "point", "table", "tr", "td", "th",
              "blockContainer"}


def local_name(element):
    return element.tag.split("}")[-1]


def clean(text):
    return " ".join(text.split())


def article_text(article):

    #  Returns the text of an article as it reads on Fedlex, without the article
    #  number, the heading and the footnotes. Paragraphs and list items each go on
    #  their own line, with their number in front ("1 La présente loi vise:", "a. ...").
    #  The footnotes (amendment history, "Abrogé par ...") are returned separately.

    lines = []
    current = []
    notes = []
    # True while the current line only holds a paragraph or item number ("1", "a.", "–")
    number_only = [False]

    def new_line():
        text = clean("".join(current))
        if text:
            lines.append(text)
        current.clear()

    def walk(element):
        name = local_name(element)

        if name == "authorialNote":
            notes.append(clean("".join(element.itertext())))
            return

        # The number of a paragraph or of a list item stays on the same line as its text
        if name == "num":
            current.append(text_without_notes(element) + " ")
            for note in element.iter(f"{{{AKN_NAMESPACE}}}authorialNote"):
                notes.append(clean("".join(note.itertext())))
            number_only[0] = True
            return

        if name == "br":
            new_line()
            return

        is_block = name in BLOCK_TAGS
        # A number keeps the text that follows on its line
        if is_block and not number_only[0]:
            new_line()

        if element.text:
            current.append(element.text)
            if element.text.strip():
                number_only[0] = False
        for child in element:
            walk(child)
            if child.tail:
                current.append(child.tail)
                if child.tail.strip():
                    number_only[0] = False

        if is_block and not number_only[0]:
            new_line()

    for child in article:
        if local_name(child) in ("num", "heading"):
            # Footnotes attached to the article number ("Abrogé par ...")
            for note in child.iter(f"{{{AKN_NAMESPACE}}}authorialNote"):
                notes.append(clean("".join(note.itertext())))
            continue
        walk(child)
    new_line()

    return "\n".join(lines), notes


def text_without_notes(element):

    #  Text of an element without its footnotes

    parts = [element.text or ""]
    for child in element:
        if local_name(child) != "authorialNote":
            parts.append(text_without_notes(child))
        if child.tail:
            parts.append(child.tail)
    return clean("".join(parts))


def heading_text(article):
    heading = article.find(f"{{{AKN_NAMESPACE}}}heading")
    return text_without_notes(heading) if heading is not None else ""


def number_text(article):
    num = article.find(f"{{{AKN_NAMESPACE}}}num")
    return text_without_notes(num) if num is not None else ""


def extract_article_texts():


    #  Stores the French text of every top-level article of every XML file in
    #  ARTICLES_TEXT_JSON, keyed by law and by article id (same ids and URIs as
    #  in the enriched graph). Grouped repealed articles (art_7_10) are split into
    #  individual articles, each with an empty text and the repeal footnote.


    abroges = load_abroges()
    output = {}

    for xml_file in sorted(XML_LAWS_DIR.glob("*.xml")):

        law_key = law_key_from_file(xml_file)
        repealed = abroges.get(law_key, set())

        root = ET.parse(xml_file).getroot()
        parent_uri, xml_uri = law_parent_uri(root)
        if parent_uri is None:
            print(f"{xml_file.name} : unexpected URI {xml_uri}, skipped")
            continue

        articles = {}
        for article in root.iter(f"{{{AKN_NAMESPACE}}}article"):
            eid = article.get("eId")
            if not eid or not ARTICLE_EID.match(eid):
                continue

            text, notes = article_text(article)
            number = number_text(article)
            heading = heading_text(article)

            for fedlex_eid in expand_range(to_fedlex_id(eid)):
                articles[fedlex_eid] = {
                    "uri": f"{parent_uri}/{fedlex_eid}",
                    "num": number,
                    "heading": heading,
                    "text": text,
                    "abroge": fedlex_eid in repealed,
                    "notes": notes,
                }

        output[law_key] = {
            "law_uri": parent_uri,
            "xml_source": xml_uri,
            "language": "fr",
            "articles": articles,
        }
        print(f"{xml_file.name} : {len(articles)} article texts saved")

    with open(ARTICLES_TEXT_JSON, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    print(f"\nSaved the article texts to {ARTICLES_TEXT_JSON}")



get_french_xml()
add_missing_articles()
extract_article_texts()