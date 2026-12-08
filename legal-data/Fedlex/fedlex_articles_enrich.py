import json
import re
import datetime
import xml.etree.ElementTree as ET
from pathlib import Path
import requests
from rdflib import Graph, URIRef, Namespace
from rdflib.namespace import RDF
from SPARQLWrapper import SPARQLWrapper, JSON


#  Retrieves the French XML of the version of each Fedlex act in force today (the
#  latest Consolidation of the CC), stores the files, and uses them to complete the
#  base graph with the articles missing from the Fedlex KG.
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
ARTICLE_TYPE = URIRef("https://fedlex.data.admin.ch/vocabulary/subdivision-type/art")

# Values used by Fedlex for the language of an expression and the format of a manifestation
FRENCH = "http://publications.europa.eu/resource/authority/language/FRA"
XML_FORMAT = "http://publications.europa.eu/resource/authority/file-type/XML"



# Finding and downloading the XML files

def find_cc_xml(cc):

    #  The ConsolidationAbstract (cc) has no file. Each dated version of the law
    #  (Consolidation) points to it with jolux:isMemberOf and has its own files.
    #  Returns (consolidation uri, French XML url) of the version in force today:
    #  the latest Consolidation with a French XML whose dateApplicability is not
    #  in the future. Returns (None, None) if there is none.

    today = datetime.date.today().isoformat()

    query = f"""
    PREFIX jolux: <http://data.legilux.public.lu/resource/ontology/jolux#>
    PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
    SELECT ?consolidation ?date ?url WHERE {{
        ?consolidation jolux:isMemberOf <{cc}> ;
                       jolux:dateApplicability ?date ;
                       jolux:isRealizedBy ?expression .
        ?expression jolux:language <{FRENCH}> ;
                    jolux:isEmbodiedBy ?manifestation .
        ?manifestation jolux:format <{XML_FORMAT}> ;
                       jolux:isExemplifiedBy ?url .
        FILTER (?date <= "{today}"^^xsd:date)
    }}
    ORDER BY DESC(?date) DESC(?url)
    LIMIT 1
    """

    # Send the query to the Fedlex SPARQL endpoint
    sparql = SPARQLWrapper(ENDPOINT)
    sparql.setQuery(query)
    sparql.setReturnFormat(JSON)
    results = sparql.query().convert()
    rows = results["results"]["bindings"]

    # No Consolidation with a French XML
    if len(rows) == 0:
        return None, None

    # The query is sorted by date (newest first) and keeps one row only
    first_row = rows[0]
    consolidation = first_row["consolidation"]["value"]
    url = first_row["url"]["value"]
    return consolidation, url


def find_work_files(work):

    #  All the files of an OC or FGA act (all languages and formats):
    #  act -> expression -> manifestation -> file

    query = f"""
    PREFIX jolux: <http://data.legilux.public.lu/resource/ontology/jolux#>
    SELECT ?url WHERE {{
        <{work}> jolux:isRealizedBy ?expression .
        ?expression jolux:isEmbodiedBy ?manifestation .
        ?manifestation jolux:isExemplifiedBy ?url .
    }}
    """

    # Send the query to the Fedlex SPARQL endpoint
    sparql = SPARQLWrapper(ENDPOINT)
    sparql.setQuery(query)
    sparql.setReturnFormat(JSON)
    results = sparql.query().convert()
    rows = results["results"]["bindings"]

    # Keep only the url of each file
    urls = []
    for row in rows:
        urls.append(row["url"]["value"])
    return urls


def get_french_xml():


    #  For each law listed in fedlex_laws.json, finds the French XML file of the
    #  version of the law in force today and downloads it locally:
    #    - laws in force: the latest Consolidation of the CC (cc -> consolidation ->
    #      expression -> manifestation -> file)
    #    - if no Consolidation has a French XML: the OC text (act -> expression ->
    #      manifestation -> file)
    #    - laws not yet in force (no CC, no OC): the FGA text
    #  A file is downloaded again when a newer version is available.


    with open(LAWS_JSON, encoding="utf-8") as f:
        laws = json.load(f)

    if XML_LOG_JSON.exists():
        with open(XML_LOG_JSON, encoding="utf-8") as f:
            log = json.load(f)
    else:
        log = {}

    try:

        for key, law in laws.items():
            path = XML_LAWS_DIR / f"{key}_fr.xml"

            # source: the Fedlex resource the file belongs to, url: the file itself
            source = None
            url = None

            # 1. Version in force today (CC)
            if law.get("cc"):
                source, url = find_cc_xml(law["cc"])

            # 2. Fallback: the OC text, then the FGA text
            if url is None:
                for kind in ("oc", "fga"):
                    work = law.get(kind)
                    if not work:
                        continue

                    files = find_work_files(work)

                    # Keep only the french version by looking at the manifestation's URL
                    xml_urls = []
                    for file_url in files:
                        if "/fr/xml/" in file_url:
                            xml_urls.append(file_url)

                    if xml_urls:
                        # Several French XML files: keep the last one (highest number)
                        xml_urls.sort()
                        source = work
                        url = xml_urls[-1]
                        break

                    # The french + XML version is not available: log the available french files
                    french_files = []
                    for file_url in files:
                        if "/fr/" in file_url:
                            french_files.append(file_url)

                    log[key] = {
                        "status": "no french XML found",
                        kind: work,
                        "french_files_available": french_files,
                    }

            # Nothing found for this law
            if url is None:
                if key not in log:
                    log[key] = {"status": "no CC, OC or FGA uri"}
                print(f"{key} : no French XML found")
                continue

            # Short name of the version for the messages: cc/2022/232/20251001
            version_name = source.split("/eli/")[-1]

            # Same file already downloaded: nothing to do
            previous = log.get(key, {})
            already_downloaded = (
                previous.get("status") == "downloaded"
                and previous.get("url") == url
                and path.exists()
            )
            if already_downloaded:
                print(f"{key} : up to date ({version_name})")
                continue

            response = requests.get(url, timeout=60)  # Download XML

            if response.status_code == 200:
                path.write_bytes(response.content)
                log[key] = {"status": "downloaded", "source": source, "url": url, "file": str(path)}
                print(f"{key} : downloaded ({version_name})")
            else:
                log[key] = {"status": f"download failed ({response.status_code})", "source": source, "url": url}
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

    #  Turns an XML eId into the article id used by Fedlex:
    #    art_12     -> art_12
    #    art_12_a   -> art_12a
    #    art_12_a_bis -> art_12abis
    #    art_7_10   -> art_7_10 (group of articles, an underscore followed by a digit is kept)

    # Part after "art_": "12_a_bis"
    number_and_suffix = eid[len("art_"):]

    # Remove every underscore that is followed by a letter: "12_a_bis" -> "12abis"
    number_and_suffix = re.sub(r"_(?=[a-z])", "", number_and_suffix)

    return "art_" + number_and_suffix


def expand_range(article_id):

    #  Repealed articles are sometimes grouped in one XML element ("Art. 7 à 10",
    #  "Art. 12 et 13" -> art_7_10, art_12_13). Returns the individual articles
    #  of the group, or the article itself when it is not a group.

    match = ARTICLE_RANGE.match(article_id)

    # Not a group: a single article
    if not match:
        return [article_id]

    # A group: one article for each number from the first to the last one
    first = int(match.group(1))
    last = int(match.group(2))

    articles = []
    for number in range(first, last + 1):
        articles.append(f"art_{number}")
    return articles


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
            article_id = to_fedlex_id(article_id)
            for single_article in expand_range(article_id):
                ids.add(single_article)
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
        cc_uri = law_uri.replace("/eli/oc/", "/eli/cc/")
        return cc_uri, xml_uri

    if "/eli/cc/" in law_uri:
        return law_uri, xml_uri

    # Laws adopted but not yet in force (no CC yet): attach to the FGA text
    if "/eli/fga/" in law_uri:
        return law_uri, xml_uri

    return None, xml_uri



# Adding the articles to the graph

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

            # Only top-level articles (art_12), not the articles nested in an
            # annex that amends another law (annex_2/lvl_u1/art_3)
            if not eid or not ARTICLE_EID.match(eid):
                continue

            # One XML element can hold several articles (art_7_10 -> art_7, art_8, art_9, art_10)
            fedlex_id = to_fedlex_id(eid)
            for single_article in expand_range(fedlex_id):
                found += 1
                law_articles.add(single_article)

                art = URIRef(f"{parent_uri}/{single_article}")

                # Already in the Fedlex data
                if str(art) in existing_articles:
                    continue

                g.add((art, RDF.type, JOLUX.LegalResourceSubdivision))
                g.add((art, JOLUX.legalResourceSubdivisionIsPartOf, base_law_uri))
                g.add((art, JOLUX.legalResourceSubdivisionType, ARTICLE_TYPE))

                existing_articles.add(str(art))
                added += 1

        # Repealed articles of the JSON that the XML does not contain (probably a typo in the JSON)
        not_in_xml = sorted(repealed - law_articles)
        if not_in_xml:
            print(f"  warning: {law_key} repealed articles not found in the XML: {not_in_xml}")

        repealed_found = len(repealed & law_articles)
        already_in_fedlex = found - added
        print(f"{xml_file.name} : {found} articles in XML (of which {repealed_found} repealed), "
              f"{already_in_fedlex} already in Fedlex, {added} added")

    g.serialize(ENRICHED_FEDLEX_TTL, format="turtle")

    new_triples = len(g) - triples_before
    print(f"\nSaved {len(g)} triples to {ENRICHED_FEDLEX_TTL} "
          f"({triples_before} base + {new_triples} new)")



# Article texts

# Elements that start a new line in the article text (paragraphs, list items, table rows...)
BLOCK_TAGS = {"paragraph", "subparagraph", "content", "p", "blockList", "listIntroduction",
              "listWrapUp", "item", "list", "intro", "wrapUp", "point", "table", "tr", "td", "th",
              "blockContainer"}


def local_name(element):

    #  Tag of an XML element without its namespace:
    #  "{http://docs.oasis-open.org/legaldocml/ns/akn/3.0}paragraph" -> "paragraph"

    full_tag = element.tag
    name = full_tag.split("}")[-1]
    return name


def clean(text):

    #  Replaces every run of spaces, tabs and line breaks by a single space
    #  and removes the spaces at the start and at the end

    words = text.split()
    return " ".join(words)


def note_text(note):

    #  Full text of a footnote (authorialNote)

    all_text = "".join(note.itertext())
    return clean(all_text)


def article_text(article):

    #  Returns the text of an article as it reads on Fedlex, without the article
    #  number, the heading and the footnotes. Paragraphs and list items each go on
    #  their own line, with their number in front ("1 La présente loi vise:", "a. ...").
    #  The footnotes (amendment history, "Abrogé par ...") are returned separately.

    lines = []      # finished lines of text
    current = []    # pieces of the line being built
    notes = []      # footnotes found in the article

    # True while the current line only holds a paragraph or item number ("1", "a.", "–")
    number_only = False

    def new_line():
        # Closes the line being built and starts a new one
        text = clean("".join(current))
        if text:
            lines.append(text)
        current.clear()

    def walk(element):
        nonlocal number_only
        name = local_name(element)

        # Footnotes are kept apart from the text
        if name == "authorialNote":
            notes.append(note_text(element))
            return

        # The number of a paragraph or of a list item stays on the same line as its text
        if name == "num":
            current.append(text_without_notes(element) + " ")
            for note in element.iter(f"{{{AKN_NAMESPACE}}}authorialNote"):
                notes.append(note_text(note))
            number_only = True
            return

        # Line break inside a paragraph
        if name == "br":
            new_line()
            return

        is_block = name in BLOCK_TAGS

        # A block starts on a new line, unless the line only holds its number
        if is_block and not number_only:
            new_line()

        # Text directly inside the element
        if element.text:
            current.append(element.text)
            if element.text.strip():
                number_only = False

        # Children of the element, then the text that follows each child
        for child in element:
            walk(child)
            if child.tail:
                current.append(child.tail)
                if child.tail.strip():
                    number_only = False

        # A block ends its line
        if is_block and not number_only:
            new_line()

    for child in article:
        # The article number and heading are stored separately (number_text, heading_text)
        if local_name(child) in ("num", "heading"):
            # Footnotes attached to the article number ("Abrogé par ...")
            for note in child.iter(f"{{{AKN_NAMESPACE}}}authorialNote"):
                notes.append(note_text(note))
            continue
        walk(child)
    new_line()

    text = "\n".join(lines)
    return text, notes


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

    #  Title of the article ("But", "Définitions"), empty if it has none

    heading = article.find(f"{{{AKN_NAMESPACE}}}heading")
    if heading is None:
        return ""
    return text_without_notes(heading)


def number_text(article):

    #  Number of the article as written in the law ("Art. 12a", "Art. 7 à 10")

    num = article.find(f"{{{AKN_NAMESPACE}}}num")
    if num is None:
        return ""
    return text_without_notes(num)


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

            # Only top-level articles, as in add_missing_articles
            if not eid or not ARTICLE_EID.match(eid):
                continue

            text, notes = article_text(article)
            number = number_text(article)
            heading = heading_text(article)

            # A group of repealed articles gives one entry per article, with the same content
            fedlex_id = to_fedlex_id(eid)
            for single_article in expand_range(fedlex_id):
                articles[single_article] = {
                    "uri": f"{parent_uri}/{single_article}",
                    "num": number,
                    "heading": heading,
                    "text": text,
                    "abroge": single_article in repealed,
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