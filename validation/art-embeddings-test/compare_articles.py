import json
from pathlib import Path


CURRENT_FOLDER = Path(__file__).resolve().parents[0]
PROJECT_ROOT = Path(__file__).resolve().parents[2]

FEDLEX_CHUNKS = PROJECT_ROOT / "legal-data" / "Fedlex" / "json" / "fedlex_articles_chunks.json"
EURLEX_CHUNKS = PROJECT_ROOT / "legal-data" / "EUR-Lex" / "json" / "eurlex_articles_chunks.json"

VECTORS_FOLDER = PROJECT_ROOT / "enrich" / "articles-embedding" / "vectors"
EMBEDDINGS_FILE = VECTORS_FOLDER / "chunk_embeddings.npy"
INDEX_FILE = VECTORS_FOLDER / "chunk_index.json"

RESULTS_FOLDER = CURRENT_FOLDER / "comparisons"
RESULTS_FOLDER.mkdir(parents=True, exist_ok=True)

SIMILAR_FILES = [
    VECTORS_FOLDER / "similar_fedlex_to_eurlex.json",
    VECTORS_FOLDER / "similar_eurlex_to_fedlex.json",
]

MAX_K = 5   # similar_articles.py stored the 5 best candidates of every article


def load_json(json_file):
    with open(json_file, encoding="utf-8") as f:
        data = json.load(f)
    return data


def load_similar_articles():

    """ Stored results of both directions """

    similar = {}
    for similar_file in SIMILAR_FILES:
        for article in load_json(similar_file):
            similar[article["uri"]] = article
    return similar


def load_article_texts():

    """ Full text of every article  """

    texts = {}
    for chunks_file in [FEDLEX_CHUNKS, EURLEX_CHUNKS]:
        data = load_json(chunks_file)
        for law in data.values():
            for article in law["articles"].values():
                texts[article["uri"]] = article["text"]
    return texts


SIMILAR = load_similar_articles()
ARTICLE_TEXTS = load_article_texts()


def compare_article(article_uri, top_k=3):

    article_uri = article_uri.strip().rstrip("/")

    if article_uri not in SIMILAR:
        print(f"Article not found : {article_uri}")
        return None

    if top_k > MAX_K:
        print(f"Only the {MAX_K} best candidates were stored, using k={MAX_K}")
        top_k = MAX_K

    source = SIMILAR[article_uri]

    if article_uri.startswith("https://fedlex"):
        direction = "Fedlex -> EUR-Lex"
    else:
        direction = "EUR-Lex -> Fedlex"

    result = {
        "direction": direction,
        "top_k": top_k,
        "source": {
            "uri": article_uri,
            "law": source["law"],
            "num": source["num"],
            "heading": source["heading"],
            "text": ARTICLE_TEXTS.get(article_uri),
        },
        "candidates": [],
    }

    # The stored candidates are already sorted from the best score to the lowest
    rank = 1
    for candidate in source["candidates"][:top_k]:
        result["candidates"].append({
            "rank": rank,
            "score": candidate["score"],
            "uri": candidate["candidate_uri"],
            "law": candidate["law"],
            "num": candidate["num"],
            "heading": candidate["heading"],
            "text": ARTICLE_TEXTS.get(candidate["candidate_uri"]),
        })
        rank += 1

    # Short summary in the console
    print(f"{source['law']} {source['num']} - {source['heading']}")
    print(f"({direction}, top {top_k})")
    for candidate in result["candidates"]:
        print(f"  {candidate['rank']}. {candidate['score']}  {candidate['law']} {candidate['num']} - {candidate['heading']}")

    # JSON file to read the texts 
    article_id = article_uri.split("/")[-1]
    file_name = f"{source['law']}_{article_id}_top{top_k}.json"
    with open(RESULTS_FOLDER / file_name, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    print(f"  -> saved in comparisons/{file_name}\n")

    return result


def read_request(line):

    """ Porcess the users input  """

    top_k = 3
    parts = line.split(",")
    article_uri = parts[0].strip()

    if len(parts) > 1:
        k_part = parts[1].strip().lower().replace(" ", "")
        k_part = k_part.replace("k=", "")
        if k_part.isdigit():
            top_k = int(k_part)
        else:
            print(f"Could not read the number of results '{parts[1].strip()}', using k=3")

    return article_uri, top_k


# Live loop
print("Type an article URI, optionally followed by ', k=<number>'. Type q to quit.")
while True:
    line = input("> ").strip()
    if line == "" or line.lower() == "q":
        break
    article_uri, top_k = read_request(line)
    compare_article(article_uri, top_k)