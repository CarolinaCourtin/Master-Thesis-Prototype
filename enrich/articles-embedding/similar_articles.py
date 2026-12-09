import json
from pathlib import Path
import numpy as np
from sklearn.metrics.pairwise import cosine_similarity

CURRENT_FOLDER = Path(__file__).resolve().parents[0]

VECTORS_FOLDER = CURRENT_FOLDER / "vectors"
EMBEDDINGS_FILE = VECTORS_FOLDER / "chunk_embeddings.npy"
INDEX_FILE = VECTORS_FOLDER / "chunk_index.json"


def load_json(json_file):
    with open(json_file, encoding="utf-8") as f:
        data = json.load(f)
    return data


def load_source(embeddings, index, source):

    """  Vectors of all the chunks of one source, and the articles of this source :
         articles = {article uri: {"law", "num", "heading", "rows": [row, row, ...]}}
         where "rows" are the positions of the articles chunksin the vectors """

    vectors = []
    articles = {}

    for i, chunk in enumerate(index): # the index file has the same order of data as in the matrix babe

        # ignore one of the source first (to only compare articles between the two sources, not a set of articles within one legislation)
        if chunk["source"] != source: 
            continue

        uri = chunk["article_uri"]
        if uri not in articles:
            articles[uri] = {
                "law": chunk["law"],
                "num": chunk["num"],
                "heading": chunk["heading"],
                "rows": [],
            }

        # "A2": {"rows": [1, 2]}} if an article is linked to multiple rows
        articles[uri]["rows"].append(len(vectors))
        vectors.append(embeddings[i])

    return np.array(vectors), articles


def article_similarity_mapping(embeddings, index, source_1, source_2, results_file, limit, cutoff):

    vectors_1, articles_1 = load_source(embeddings, index, source_1)
    vectors_2, articles_2 = load_source(embeddings, index, source_2)

    uris_1 = list(articles_1.keys())
    uris_2 = list(articles_2.keys())

    # Cosine similarity of every chunk of source_1 with every chunk of source_2
    sim_chunks = cosine_similarity(vectors_1, vectors_2)

    # To retrieve the best ARTICLE instead of chunk, we loom at the best scored chunk among the second sources resutls
    best_per_article_1 = []
    for uri in uris_1:
        rows = articles_1[uri]["rows"]
        best_per_article_1.append(sim_chunks[rows].max(axis=0))
    best_per_article_1 = np.array(best_per_article_1)


    # one column per article of source_2 (best of its chunks)
    sim_articles = np.zeros((len(uris_1), len(uris_2)))
    for j, uri in enumerate(uris_2):
        columns = articles_2[uri]["rows"]
        sim_articles[:, j] = best_per_article_1[:, columns].max(axis=1)


    # sim_articles[i, j] = similarity of article i of source_1 and article j of source_2
    results = []
    for i, uri in enumerate(uris_1):
        top = sim_articles[i].argsort()[::-1][:limit] # limit = K

        candidates = []
        for j in top:
            score = round(float(sim_articles[i, j]) * 100, 1)
            if cutoff is not None and score < cutoff:
                continue
            candidates.append({
                "candidate_uri": uris_2[j],
                "law": articles_2[uris_2[j]]["law"],
                "num": articles_2[uris_2[j]]["num"],
                "heading": articles_2[uris_2[j]]["heading"],
                "score": score,
            })

        results.append({
            "uri": uri,
            "law": articles_1[uri]["law"],
            "num": articles_1[uri]["num"],
            "heading": articles_1[uri]["heading"],
            "candidates": candidates,
        })

    with open(VECTORS_FOLDER / results_file, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    print(f"{len(results)} {source_1} articles -> top {limit} {source_2} articles : {results_file}")
    return results


embeddings = np.load(EMBEDDINGS_FILE)

print("Matrix shape : ", embeddings.shape)       
print("First 5 examples of rows : ", embeddings[0][:5], "\n")


index = load_json(INDEX_FILE)

article_similarity_mapping(embeddings, index, "Fedlex", "EUR-Lex", "similar_fedlex_to_eurlex.json", limit=5, cutoff=None)
article_similarity_mapping(embeddings, index, "EUR-Lex", "Fedlex", "similar_eurlex_to_fedlex.json", limit=5, cutoff=None)