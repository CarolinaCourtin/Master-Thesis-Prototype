import csv
import json
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt


CURRENT_FOLDER = Path(__file__).resolve().parents[0]
MAPPING_SCORES = CURRENT_FOLDER / "data" / "mapping_scores"
RESOURCES = CURRENT_FOLDER / "data" / "resources"
EVALUATION = CURRENT_FOLDER / "data" / "evaluation"
OUTPUT = EVALUATION / "hits_curves_full"
EVALUATION.mkdir(exist_ok=True)
OUTPUT.mkdir(exist_ok=True)

BENCHMARK = RESOURCES / "jolux_alignements_eli_annotated.csv"
VERSION = "rule_translated"            # main resource

METHODS = {
    "fuzzy": "token_set",
    "tfidf": "tfidf",
    "embedding": "embedding",
}

TYPES = {
    "class": "classes",
    "property": "properties",
}

MODES = {
    "strict": {"exactMatch"},
    "lenient": {"exactMatch", "broadMatch", "narrowMatch", "relatedMatch"},
}

# full length of the candidate lists: 21 ELI classes, 84 ELI properties
K_FULL = {"class": list(range(1, 22)), "property": list(range(1, 85))}

# k values shown as labels on the union curve
K_LABELS = [1, 3, 5, 10]

METHOD_COLORS = {"fuzzy": "#e0257f", "tfidf": "#9930f4", "embedding": "#00b894", "union": "#222222"}
METHOD_LINESTYLES = {"fuzzy": "-", "tfidf": "--", "embedding": ":", "union": "-"}


# Loading the datasets
def load_benchmark(benchmark_file, element_type, allowed_relations):

    """ Returns {jolux_uri: {eli_uri, ...}} for one type, keeping only the allowed relations """

    gold = {}
    with open(benchmark_file, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["type"] != element_type:
                continue
            if row["relation"] not in allowed_relations:
                continue
            if row["source_uri"] not in gold:
                gold[row["source_uri"]] = set()
            gold[row["source_uri"]].add(row["eli_uri"])
    return gold


def load_rankings(results_file):

    """ Returns {jolux_uri: [(eli_uri, score), ...]} ranked best first """

    with open(results_file, encoding="utf-8") as f:
        results = json.load(f)

    rankings = {}
    for element in results:
        recs = []
        for candidate in element["candidates"]:
            recs.append((candidate["candidate_uri"], candidate["score"]))
        rankings[element["uri"]] = recs
    return rankings


def pessimistic_rank(recs, item):

    """ Rank of the item, placed last among candidates with the same score. None if absent. """

    item_score = None
    for candidate, score in recs:
        if candidate == item:
            item_score = score
            break

    if item_score is None:
        return None

    rank = 0
    for candidate, score in recs:
        if score >= item_score:
            rank += 1
    return rank


# Metrics
def hit_rate(rankings, gold, k):

    """ Share of gold elements with at least one acceptable match within the first k positions """

    hits = []
    for user, relevant_items in gold.items():
        recs = rankings[user]

        best_rank = None
        for item in relevant_items:
            rank = pessimistic_rank(recs, item)
            if rank is not None and (best_rank is None or rank < best_rank):
                best_rank = rank

        if best_rank is not None and best_rank <= k:
            hits.append(1)
        else:
            hits.append(0)

    return np.mean(hits)


def union_hit_rate(fuzzy_rankings, embedding_rankings, gold, k):

    """
    For each gold element, the expert sees the union of the fuzzy top-k and the embedding top-k
    (duplicates counted once). Returns (hit rate, average number of candidates shown).
    The top-k uses the same pessimistic rank as the other metrics.

    """

    hits = []
    sizes = []
    for user, relevant_items in gold.items():

        shown = set()
        for rankings in (fuzzy_rankings, embedding_rankings):
            recs = rankings[user]
            for candidate, score in recs:
                if pessimistic_rank(recs, candidate) <= k:
                    shown.add(candidate)

        found = False
        for item in relevant_items:
            if item in shown:
                found = True

        if found:
            hits.append(1)
        else:
            hits.append(0)
        sizes.append(len(shown))

    return np.mean(hits), np.mean(sizes)


# Plots
def plot_full_curves(curves, element_type, mode, output_file):

    """ Hits@k for the three methods, from k = 1 to the total number of ELI candidates """

    k_values = K_FULL[element_type]
    fig, ax = plt.subplots(figsize=(8, 5))

    for method in METHODS:
        ax.plot(k_values, curves[(element_type, mode, method)],
                color=METHOD_COLORS[method], linestyle=METHOD_LINESTYLES[method],
                linewidth=2, label=method)

    ax.set_title(f"Hits@k up to the full candidate list ({element_type}, {mode}, {VERSION})", fontsize=12)
    ax.set_xlabel(f"k (number of candidates shown, out of {len(k_values)})")
    ax.set_ylabel("Hits@k")
    ax.set_ylim(0, 1.02)
    ax.set_xlim(1, len(k_values))
    if element_type == "class":
        ax.set_xticks(k_values)
    else:
        ax.set_xticks([1, 5, 10, 20, 30, 40, 50, 60, 70, 84])
    ax.grid(axis="y", color="#e5e5e5", linewidth=0.8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(frameon=False, loc="lower right")

    fig.tight_layout()
    fig.savefig(output_file, dpi=150)
    plt.close(fig)


def plot_union_curve(curves, union_curves, element_type, mode, output_file):

    """
    Hits against the number of candidates the expert actually sees :
    fuzzy alone and embedding alone show k candidates, the union shows its average size.

    """

    k_values = K_FULL[element_type]
    fig, ax = plt.subplots(figsize=(8, 5))

    for method in ["fuzzy", "embedding"]:
        ax.plot(k_values, curves[(element_type, mode, method)],
                color=METHOD_COLORS[method], linestyle=METHOD_LINESTYLES[method],
                linewidth=2, label=f"{method} alone")

    union_hits = []
    union_sizes = []
    for k, hits, size in union_curves[(element_type, mode)]:
        union_hits.append(hits)
        union_sizes.append(size)
    ax.plot(union_sizes, union_hits, color=METHOD_COLORS["union"], linestyle=METHOD_LINESTYLES["union"],
            linewidth=2.5, marker="o", markersize=4, label="union fuzzy + embedding")

    # label a few points of the union curve with the k used per method
    for k, hits, size in union_curves[(element_type, mode)]:
        if k in K_LABELS:
            ax.annotate(f"k={k}", (size, hits), textcoords="offset points", xytext=(4, -12), fontsize=8)

    ax.set_title(f"Union of fuzzy and embedding shortlists ({element_type}, {mode}, {VERSION})", fontsize=12)
    ax.set_xlabel("number of distinct candidates shown to the user")
    ax.set_ylabel("share of elements with an acceptable match shown")
    ax.set_ylim(0, 1.02)
    ax.set_xlim(1, len(k_values))
    if element_type == "class":
        ax.set_xticks(k_values)
    else:
        ax.set_xticks([1, 5, 10, 20, 30, 40, 50, 60, 70, 84])
    ax.grid(axis="y", color="#e5e5e5", linewidth=0.8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(frameon=False, loc="lower right")

    fig.tight_layout()
    fig.savefig(output_file, dpi=150)
    plt.close(fig)


curves = {}           # (type, mode, method) -> [Hits@1, Hits@2, ...]
union_curves = {}     # (type, mode) -> [(k, hits, average candidates shown), ...]
union_table = []      # one line per (type, mode, k) for the csv file

for element_type, type_in_file in TYPES.items():

    rankings_per_method = {}
    for method, method_in_file in METHODS.items():
        results_file = MAPPING_SCORES / "JOLUX_ELI" / VERSION / f"jolux_eli_{type_in_file}_{method_in_file}_matching_results.json"
        rankings_per_method[method] = load_rankings(results_file)

    for mode, allowed_relations in MODES.items():
        gold = load_benchmark(BENCHMARK, element_type, allowed_relations)

        # full curve for each method
        for method in METHODS:
            curve = []
            for k in K_FULL[element_type]:
                curve.append(hit_rate(rankings_per_method[method], gold, k))
            curves[(element_type, mode, method)] = curve

        # union curve
        union_curve = []
        for k in K_FULL[element_type]:
            hits, size = union_hit_rate(rankings_per_method["fuzzy"], rankings_per_method["embedding"], gold, k)
            union_curve.append((k, hits, size))
            union_table.append({
                "type": element_type,
                "mode": mode,
                "k_per_method": k,
                "avg_candidates_shown": round(size, 1),
                "hits_union": round(hits, 3),
                "hits_fuzzy": round(curves[(element_type, mode, "fuzzy")][k - 1], 3),
                "hits_embedding": round(curves[(element_type, mode, "embedding")][k - 1], 3),
            })
        union_curves[(element_type, mode)] = union_curve

        plot_full_curves(curves, element_type, mode,
                         OUTPUT / f"hits_full_{element_type}_{mode}.png")
        plot_union_curve(curves, union_curves, element_type, mode,
                         OUTPUT / f"hits_union_{element_type}_{mode}.png")

# save the union values
columns = list(union_table[0].keys())
with open(OUTPUT / "union_hits.csv", "w", encoding="utf-8", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=columns)
    writer.writeheader()
    for line in union_table:
        writer.writerow(line)

# print the first values of the union curve
print(f"{'type':9} {'mode':8} {'k':>3} {'shown':>6} {'union':>6} {'fuzzy':>6} {'emb':>6}")
for line in union_table:
    if line["k_per_method"] in [1, 2, 3, 5, 10, 15, 20]:
        print(f"{line['type']:9} {line['mode']:8} {line['k_per_method']:>3} {line['avg_candidates_shown']:>6} "
              f"{line['hits_union']:>6} {line['hits_fuzzy']:>6} {line['hits_embedding']:>6}")
