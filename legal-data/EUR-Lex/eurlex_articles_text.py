import json
import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

from rdflib import Graph, URIRef, Namespace


#  Stores the French text of every article of the EU laws in a JSON file.
#
#  The articles are the ones already in the enriched graph (added by
#  add_eurlex_articles.py), and their text is read from the files that this script
#  downloaded (Formex XML, or HTML for the old acts), listed in articles_log.json.
#  Nothing is downloaded and the graph is not changed.
#
#  Output: json/eurlex_articles_text.json
#    law -> articles -> "art_5" -> uri, num, heading, text, abroge, quoted, notes

CURRENT_FOLDER = Path(__file__).resolve().parents[0]

XML_DIR = CURRENT_FOLDER / "XML_Eurlex_laws"
JSON_FOLDER = CURRENT_FOLDER / "json"
TTL_FOLDER = CURRENT_FOLDER / "ttl"

LAWS_JSON = JSON_FOLDER / "eurlex_laws.json"
ARTICLES_LOG = XML_DIR / "articles_log.json"
ENRICHED_EURLEX_TTL = TTL_FOLDER / "eurlex_data_enriched_articles.ttl"

ARTICLES_TEXT_JSON = JSON_FOLDER / "eurlex_articles_text.json"

ELI = Namespace("http://data.europa.eu/eli/ontology#")

# Latin suffixes of the French article numbers, as letters: "Article 5 bis" -> 5a
LATIN_SUFFIXES = ["bis", "ter", "quater", "quinquies", "sexies", "septies", "octies",
                  "nonies", "decies", "undecies", "duodecies", "terdecies", "quaterdecies",
                  "quindecies", "sexdecies", "septdecies", "octodecies", "novodecies", "vicies"]



# Small helpers

def clean(text):

    #  Replaces every run of spaces, tabs and line breaks by a single space
    #  and removes the spaces at the start and at the end

    words = text.split()
    return " ".join(words)


def number_from_identifier(identifier):

    #  Formex IDENTIFIER of an article -> article number, as in the graph:
    #  "001" -> "1", "005A" -> "5a"

    number = identifier.lstrip("0")
    return number.lower()


def number_from_title(title):

    #  Article title -> article number, as in the graph:
    #    "Article premier" -> "1", "Article 12" -> "12", "Article 15 bis" -> "15a"
    #  Returns None if the text is not an article title.

    title = clean(title)
    match = re.fullmatch(r"Article\s+(premier|\d+)\s*([a-z]*)", title, re.IGNORECASE)
    if not match:
        return None

    number = match.group(1).lower()
    suffix = match.group(2).lower()

    if number == "premier":
        number = "1"

    # bis -> a, ter -> b, ...
    if suffix in LATIN_SUFFIXES:
        position = LATIN_SUFFIXES.index(suffix)
        suffix = chr(ord("a") + position)

    return number + suffix


def is_repealed(text):

    #  An article is repealed ("supprimé", "abrogé") when that is all its text says

    words = text.replace("(", " ").replace(")", " ").replace(".", " ").lower().split()
    if not words:
        return True
    for word in words:
        if word not in ("supprimé", "supprimée", "abrogé", "abrogée", "…", "..."):
            return False
    return True



# Articles graph

def graph_articles(g, work):

    #  Article numbers of a law in the enriched graph, as {number: article uri}

    articles = {}
    for article in g.subjects(ELI.is_part_of, work):
        number = g.value(article, ELI.number)
        if number is None:
            # No eli:number: take it from the URI (.../art_5a)
            number = str(article).rsplit("/art_", 1)[-1]
        articles[str(number)] = str(article)
    return articles



# Text of a Formex article

# Root elements of the Formex files that never hold articles
NOT_ACT_ROOTS = {"DOC", "TOC", "PUBLICATION", "ANNEX"}

# Elements that start a new line in the article text
FORMEX_BLOCKS = {"PARAG", "ALINEA", "P", "ITEM", "LIST", "NP", "TBL", "ROW", "GR.SEQ"}


def formex_text(element, notes):

    #  Text of a Formex element. Paragraphs and list items go on their own line, with
    #  their number in front ("1. Le traitement ...", "a) la personne ..."). Footnotes
    #  (NOTE) are added to notes instead of the text. Quotation marks are written out.

    lines = []      # finished lines
    current = []    # pieces of the line being built

    # True while the current line only holds a paragraph or item number ("1.", "a)")
    number_only = False

    def new_line():
        text = clean("".join(current))
        if text:
            lines.append(text)
        current.clear()

    def add_text(text):
        nonlocal number_only
        current.append(text)
        if text.strip():
            number_only = False

    def walk(node):
        nonlocal number_only
        name = node.tag

        # Footnotes are kept apart from the text
        if name == "NOTE":
            notes.append(clean("".join(node.itertext())))
            if node.tail:
                add_text(node.tail)
            return

        # Number of a paragraph or of a list item: stays on the line of its text
        if name in ("NO.PARAG", "NO.P"):
            new_line()
            current.append(clean("".join(node.itertext())) + " ")
            number_only = True
            if node.tail:
                add_text(node.tail)
            return

        # Quotation marks are empty elements in Formex
        if name == "QUOT.START":
            add_text("«")
        elif name == "QUOT.END":
            add_text("»")

        is_block = name in FORMEX_BLOCKS

        # A block starts on a new line, unless the line only holds its number
        if is_block and not number_only:
            new_line()

        if node.text:
            add_text(node.text)

        for child in node:
            walk(child)

        # A block ends its line
        if is_block and not number_only:
            new_line()

        if node.tail:
            add_text(node.tail)

    walk(element)
    new_line()
    return "\n".join(lines)


def formex_article(article):

    #  Title, heading, text and footnotes of a Formex ARTICLE element

    title = article.find("TI.ART")
    if title is not None:
        title = clean("".join(title.itertext()))
    else:
        title = ""

    heading = article.find("STI.ART")
    if heading is not None:
        heading = clean("".join(heading.itertext()))
    else:
        heading = ""

    # Text of the article, without its title and heading
    notes = []
    parts = []
    for child in article:
        if child.tag in ("TI.ART", "STI.ART"):
            continue
        part = formex_text(child, notes)
        if part:
            parts.append(part)
    text = "\n".join(parts)

    return title, heading, text, notes


def articles_from_formex(path):

    #  All the ARTICLE elements of a Formex file, as a list of dicts.
    #  "quoted" is True for an article written inside another article: an amending
    #  act quoting the new articles of the act it amends (eIDAS2, open internet
    #  regulation, UCPD). The recitals of the preamble (CONSID) are not ARTICLE
    #  elements, so they never appear here.

    root = ET.parse(path).getroot()

    # Manifest, table of contents and annex files: no articles
    if root.tag in NOT_ACT_ROOTS:
        return []

    # Parent of each element, to look at the ancestors of an article
    parents = {}
    for parent in root.iter():
        for child in parent:
            parents[child] = parent

    articles = []

    for article in root.iter("ARTICLE"):

        # Tags of all the ancestors of the article
        ancestors = []
        parent = parents.get(article)
        while parent is not None:
            ancestors.append(parent.tag)
            parent = parents.get(parent)

        quoted = "ARTICLE" in ancestors or "QUOT.S" in ancestors or "QUOT.STRUCT" in ancestors

        title, heading, text, notes = formex_article(article)

        # Number from the IDENTIFIER attribute (as in add_eurlex_articles.py), else from the title
        identifier = article.get("IDENTIFIER")
        if identifier:
            number = number_from_identifier(identifier)
        else:
            number = number_from_title(title)
        if not number:
            continue

        articles.append({
            "number": number,
            "num": title,
            "heading": heading,
            "text": text,
            "notes": notes,
            "quoted": quoted,
        })

    return articles



# Text of an HTML article

class ParagraphCollector(HTMLParser):

    #  Reads an HTML page and keeps its paragraphs in order, as a list of texts.
    #  A paragraph is the text of a <p>, <div>, <td>, <li> or <h1>...<h6> element.

    BLOCKS = {"p", "div", "td", "th", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.paragraphs = []
        self.current = []
        self.skip = 0   # inside <script> or <style>

    def close_paragraph(self):
        text = clean("".join(self.current))
        if text:
            self.paragraphs.append(text)
        self.current = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        if tag in self.BLOCKS:
            self.close_paragraph()
        if tag == "br":
            self.current.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip -= 1
        if tag in self.BLOCKS:
            self.close_paragraph()

    def handle_data(self, data):
        if not self.skip:
            self.current.append(data)


def articles_from_html(path):

    #  Articles of an HTML page (old acts without Formex). An article starts at a
    #  paragraph that only says "Article 12" and ends at the next one. The text before
    #  the first article (recitals) and after the end of the enacting terms
    #  ("Fait à ...", annexes) is ignored. The heading is the short line that
    #  directly follows the title.

    collector = ParagraphCollector()
    html = path.read_bytes().decode("utf-8", errors="replace")
    collector.feed(html)
    collector.close_paragraph()

    articles = []
    current = None

    for text in collector.paragraphs:

        # End of the enacting terms
        if current is not None:
            if text.startswith("Fait à") or re.match(r"ANNEXE\b", text):
                break

        # Start of a new article
        number = number_from_title(text)
        if number is not None:
            current = {"number": number, "num": text, "heading": "", "lines": []}
            articles.append(current)
            continue

        # Text before the first article (title, recitals)
        if current is None:
            continue

        # Heading: the first line after the title, if it is short and is not a
        # numbered paragraph ("1.", "a)") nor the end of a sentence
        is_first_line = not current["lines"] and not current["heading"]
        looks_like_heading = (
            len(text) < 150
            and not re.match(r"^(\d+|[a-z])[\.\)]", text)
            and not text.endswith((".", ";", ":"))
            and not is_repealed(text)
        )
        if is_first_line and looks_like_heading:
            current["heading"] = text
            continue

        current["lines"].append(text)

    result = []
    for article in articles:
        result.append({
            "number": article["number"],
            "num": article["num"],
            "heading": article["heading"],
            "text": "\n".join(article["lines"]),
            "notes": [],
            "quoted": False,
        })
    return result



# Main

def law_files(log_entry):

    #  Local files of a law, from articles_log.json. The log stores the full path of
    #  the computer where add_eurlex_articles.py ran: only the file name is used, and
    #  the file is looked up in XML_Eurlex_laws.

    files = []
    for logged_path in log_entry.get("files", []):
        name = logged_path.replace("\\", "/").split("/")[-1]
        path = XML_DIR / name
        if path.exists():
            files.append(path)
        else:
            print(f"  warning: {name} not found in {XML_DIR.name}")
    return files


def extract_eurlex_article_texts():

    #  For each law: reads the articles of the enriched graph, finds the text of each
    #  one in the downloaded files, and stores everything in ARTICLES_TEXT_JSON.
    #  When the same number appears several times in the files (an amending act
    #  quoting an article that has the same number as one of its own), the article
    #  of the act itself is used.

    with open(LAWS_JSON, encoding="utf-8") as f:
        laws = json.load(f)

    with open(ARTICLES_LOG, encoding="utf-8") as f:
        log = json.load(f)

    g = Graph()
    g.parse(ENRICHED_EURLEX_TTL, format="turtle")

    output = {}

    for key, law in laws.items():
        work = URIRef(law["cellar"])
        in_graph = graph_articles(g, work)

        log_entry = log.get(key, {})
        files = law_files(log_entry)

        # Every article found in the files, by number. Articles of the act itself
        # come before the quoted ones, so they are preferred.
        found = {}
        for path in files:
            if path.suffix == ".html":
                articles = articles_from_html(path)
            else:
                articles = articles_from_formex(path)

            for article in articles:
                number = article["number"]
                if number not in found:
                    found[number] = article
                elif found[number]["quoted"] and not article["quoted"]:
                    found[number] = article

        # One entry per article of the graph, in the order of the numbers
        def sort_key(number):
            digits = re.match(r"\d+", number)
            return (int(digits.group()) if digits else 0, number)

        law_articles = {}
        missing = []
        for number in sorted(in_graph, key=sort_key):
            article = found.get(number)
            if article is None:
                missing.append(number)
                continue

            law_articles[f"art_{number}"] = {
                "uri": in_graph[number],
                "num": article["num"],
                "heading": article["heading"],
                "text": article["text"],
                "abroge": is_repealed(article["text"]),
                "quoted": article["quoted"],
                "notes": article["notes"],
            }

        output[key] = {
            "name": law.get("name"),
            "celex": law.get("celex"),
            "law_uri": str(work),
            "format": log_entry.get("format"),
            "files": [path.name for path in files],
            "language": "fr",
            "articles": law_articles,
        }

        quoted = 0
        for article in law_articles.values():
            if article["quoted"]:
                quoted += 1

        message = f"{key} : {len(law_articles)}/{len(in_graph)} article texts saved"
        if quoted:
            message += f" ({quoted} quoted from an amended act)"
        if missing:
            message += f", no text found for {missing}"
        print(message)

    with open(ARTICLES_TEXT_JSON, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    print(f"\nSaved the article texts to {ARTICLES_TEXT_JSON}")


extract_eurlex_article_texts()