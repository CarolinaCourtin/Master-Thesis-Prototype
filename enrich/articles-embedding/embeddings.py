import json
from pathlib import Path
import numpy as np
from sentence_transformers import SentenceTransformer


CURRENT_FOLDER = Path(__file__).resolve().parents[0]
PROJECT_ROOT = Path(__file__).resolve().parents[2]

FEDLEX_CHUNKS = PROJECT_ROOT / "legal-data" / "Fedlex" / "json" / "fedlex_articles_chunks.json"
EURLEX_CHUNKS = PROJECT_ROOT / "legal-data" / "EUR-Lex" / "json" / "eurlex_articles_chunks.json"

VECTORS_FOLDER = CURRENT_FOLDER / "vectors"
VECTORS_FOLDER.mkdir(parents=True, exist_ok=True)

EMBEDDINGS_FILE = VECTORS_FOLDER / "chunk_embeddings.npy"
INDEX_FILE = VECTORS_FOLDER / "chunk_index.json"

MODEL_NAME = "intfloat/multilingual-e5-large"
PREFIX = "query: "        # prefix expected by the e5 models (same for every text)


def load_json(json_file):
    with open(json_file, encoding="utf-8") as f:
        data = json.load(f)
    return data


def collect_chunks(source, chunks_file):

    """ Text to embed and description of every chunk of one source
        The heading of the article is put in front of each chunk, to give it context """

    texts = []
    index = []

    data = load_json(chunks_file)
    for law_key, law in data.items():
        for article_id, article in law["articles"].items():
            if article.get("quoted"):
                continue

            for chunk in article["chunks"]:

                if article["heading"]:
                    text = PREFIX + article["heading"] + "\n" + chunk["text"] # we add the heanding of an article to give it more context (if its available)
                else:
                    text = PREFIX + chunk["text"]

                texts.append(text)

                # the index allows to keep the id of each embedded text in the SAME ORDRER as in the final matrix (to retrieve them)
                index.append({
                    "source": source,
                    "law": law_key,
                    "article_id": article_id,
                    "article_uri": article["uri"],
                    "num": article["num"],
                    "heading": article["heading"],
                    "chunk_uri": chunk["uri"],
                })

    return texts, index


def embed_chunks():

    fedlex_texts, fedlex_index = collect_chunks("Fedlex", FEDLEX_CHUNKS)
    eurlex_texts, eurlex_index = collect_chunks("EUR-Lex", EURLEX_CHUNKS)

    # combine fedlex and eurlex texts together to have one big numpy file instead of two 
    texts = fedlex_texts + eurlex_texts
    index = fedlex_index + eurlex_index
    print(f"{len(fedlex_texts)} Fedlex chunks + {len(eurlex_texts)} EUR-Lex chunks to embed")

    model = SentenceTransformer(MODEL_NAME)

    embeddings = model.encode(texts, batch_size=16, show_progress_bar=True,
                              normalize_embeddings=True)

    np.save(EMBEDDINGS_FILE, embeddings.astype(np.float32))
    with open(INDEX_FILE, "w", encoding="utf-8") as f:
        json.dump(index, f, indent=2, ensure_ascii=False)

    print(f"Saved {embeddings.shape[0]} vectors of size {embeddings.shape[1]} to {EMBEDDINGS_FILE}")
    print(f"Saved the description of each vector to {INDEX_FILE}")


embed_chunks()