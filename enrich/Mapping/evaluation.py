import csv
import json
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt


CURRENT_FOLDER = Path(__file__).resolve().parents[0]
MAPPING_SCORES = CURRENT_FOLDER / "data" / "mapping_scores"
RESOURCES = CURRENT_FOLDER / "data" / "resources"
EVALUATION = CURRENT_FOLDER / "data" / "evaluation"
EVALUATION.mkdir(exist_ok=True)

(EVALUATION / "plots").mkdir(exist_ok=True)

BENCHMARK = RESOURCES / "jolux_alignements_eli_annotated.csv"

VERSIONS = ["complete_translated", "rule_translated"]

METHODS = {
    "fuzzy": "token_set",
    "tfidf": "tfidf",
    "embedding": "embedding",
}

TYPES = {
    "class": "classes",
    "property": "properties",
}

# which relations count as a correct answer
MODES = {
    "strict": {"exactMatch"},
    "lenient": {"exactMatch", "broadMatch", "narrowMatch", "relatedMatch"},
}

K_VALUES = [1, 3, 5, 10]       
K_CURVE = list(range(1, 11))     

# one fixed color + marker per method for plots
METHOD_COLORS = {"fuzzy": "#e0257f", "tfidf": "#9930f4", "embedding": "#00b894"}
METHOD_MARKERS = {"fuzzy": "o", "tfidf": "s", "embedding": "^"}

# different line styles and marker sizes so that lines with identical values stay visible
METHOD_LINESTYLES = {"fuzzy": "-", "tfidf": "--", "embedding": ":"}
METHOD_MARKERSIZES = {"fuzzy": 9, "tfidf": 6, "embedding": 6}


# Loading the datasets 
def load_benchmark(benchmark_file, element_type, allowed_relations):

    """
    allowed_relation = keeping only the exactMatch elements of the goldset or the others
    element_type = classes / properties
    Returns the dataset of the filtered goldset

    """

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

    """ Getting the list of ELI candidates ranked by best first """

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

    """
    If several candidates have the same score,
    the gold item is placed LAST among them, so a tie never helps a method
    Allows for having a linger list of candidates (semi automatic approach)
    Returns None if the item is not in the list

    """

    item_score = None
    for candidate, score in recs:
        if candidate == item:
            item_score = score
            break

    if item_score is None:
        return None

    # number of candidates with a score >= the gold item's score
    rank = 0
    for candidate, score in recs:
        if score >= item_score:
            rank += 1
    return rank



# Metrics
def hit_rate(rankings, gold, k):
    hits = []
    for user, relevant_items in gold.items():          # only the gold elements
        recs = rankings[user]

        # best (smallest) rank among the relevant items of this element
        best_rank = None
        for item in relevant_items:
            rank = pessimistic_rank(recs, item)
            if rank is not None and (best_rank is None or rank < best_rank):
                best_rank = rank

        # hit if at least one relevant item is within the first k positions
        if best_rank is not None and best_rank <= k:
            hits.append(1)
        else:
            hits.append(0)

    return np.mean(hits)


def mrr(rankings, gold):
    reciprocal_ranks = []
    for user, relevant_items in gold.items():
        recs = rankings[user]

        best_rank = None
        for item in relevant_items:
            rank = pessimistic_rank(recs, item)
            if rank is not None and (best_rank is None or rank < best_rank):
                best_rank = rank

        if best_rank is not None:
            reciprocal_ranks.append(1 / best_rank)      # only the first relevant item counts
        else:
            reciprocal_ranks.append(0)

    return np.mean(reciprocal_ranks)


def map_score(rankings, gold):
    average_precisions = []
    for user, relevant_items in gold.items():
        recs = rankings[user]

        # positions of all relevant items, best first
        ranks = []
        for item in relevant_items:
            rank = pessimistic_rank(recs, item)
            if rank is not None:
                ranks.append(rank)
        ranks.sort()

        # precision at the position of each relevant item
        score = 0
        n_relevant = 0
        for rank in ranks:
            n_relevant += 1
            score += n_relevant / rank

        average_precisions.append(score / len(relevant_items))

    return np.mean(average_precisions)


def mean_rank(rankings, gold):
    ranks = []
    for user, relevant_items in gold.items():
        recs = rankings[user]

        best_rank = None
        for item in relevant_items:
            rank = pessimistic_rank(recs, item)
            if rank is not None and (best_rank is None or rank < best_rank):
                best_rank = rank
        ranks.append(best_rank)

    return np.mean(ranks), np.median(ranks)



# Plots
def plot_hits_curve(curves, version, element_type, mode, output_file):

    """ One figure = one Hits@k curve graph (one version, one type, one mode), one line per method """

    fig, ax = plt.subplots(figsize=(7, 5))

    for method in METHODS:
        values = curves[(element_type, mode, method)]
        ax.plot(K_CURVE, values,
                color=METHOD_COLORS[method], marker=METHOD_MARKERS[method],
                markersize=METHOD_MARKERSIZES[method], linestyle=METHOD_LINESTYLES[method],
                linewidth=2, label=method)

    ax.set_title(f"Hits@k JOLux - ELI ({element_type}, {mode}, {version})", fontsize=12)
    ax.set_xlabel("k (number of candidates shown)")
    ax.set_ylabel("Hits@k")
    ax.set_ylim(0, 1.02)
    ax.set_xticks(K_CURVE)
    ax.grid(axis="y", color="#e5e5e5", linewidth=0.8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(frameon=False, loc="lower right")

    fig.tight_layout()
    fig.savefig(output_file, dpi=150)
    plt.close(fig)


def plot_metric_bars(table, metric, metric_label, element_type, mode, output_file):

    """
    One figure = one bar chart for one metric ("mrr", "map" or "median_rank"),
    one type and one mode. One group of bars per translation version, one bar per method.

    """

    fig, ax = plt.subplots(figsize=(7, 5))
    bar_width = 0.25

    method_index = 0
    for method in METHODS:
        x_positions = []
        heights = []
        version_index = 0
        for version in VERSIONS:
            for line in table:
                if (line["version"] == version and line["type"] == element_type
                        and line["mode"] == mode and line["method"] == method):
                    x_positions.append(version_index + (method_index - 1) * bar_width)
                    heights.append(line[metric])
            version_index += 1

        bars = ax.bar(x_positions, heights, width=bar_width - 0.02,
                      color=METHOD_COLORS[method], label=method)
        if metric == "median_rank":
            ax.bar_label(bars, fmt="%.1f", fontsize=8, padding=2)
        else:
            ax.bar_label(bars, fmt="%.2f", fontsize=8, padding=2)
        method_index += 1

    ax.set_title(f"{metric_label} JOLux - ELI ({element_type}, {mode})", fontsize=12)
    ax.set_xticks(range(len(VERSIONS)))
    ax.set_xticklabels(VERSIONS)
    ax.set_ylabel(metric_label)


    if metric in ("median_rank", "mean_rank"):
        highest = 0
        for line in table:
            if line["median_rank"] > highest:
                highest = line["median_rank"]
        ax.set_ylim(0, highest + 1)
    else:
        ax.set_ylim(0, 1.05)

    ax.grid(axis="y", color="#e5e5e5", linewidth=0.8)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(frameon=False, loc="upper left", ncol=3)

    fig.tight_layout()
    fig.savefig(output_file, dpi=150)
    plt.close(fig)



table = []          # one line per (version, type, mode, method)

for version in VERSIONS:

    curves = {}   # for representing the Hits rates (from 0 to 10)

    for element_type, type_in_file in TYPES.items():
        for method, method_in_file in METHODS.items():

            results_file = MAPPING_SCORES / "JOLUX_ELI" / version / f"jolux_eli_{type_in_file}_{method_in_file}_matching_results.json"
            rankings = load_rankings(results_file)

            for mode, allowed_relations in MODES.items():
                gold = load_benchmark(BENCHMARK, element_type, allowed_relations)

                line = {
                    "version": version,
                    "type": element_type,
                    "mode": mode,
                    "method": method,
                    "n_elements": len(gold),
                }
                for k in K_VALUES:
                    line[f"hits@{k}"] = hit_rate(rankings, gold, k)
                line["mrr"] = mrr(rankings, gold)
                line["map"] = map_score(rankings, gold)
                line["mean_rank"], line["median_rank"] = mean_rank(rankings, gold)
                table.append(line)

                curve = []
                for k in K_CURVE:
                    curve.append(hit_rate(rankings, gold, k))
                curves[(element_type, mode, method)] = curve

    for element_type in TYPES:
        for mode in MODES:
            output_file = EVALUATION / "plots" / f"hits_at_k_{element_type}_{mode}_{version}.png"
            plot_hits_curve(curves, version, element_type, mode, output_file)

for element_type in TYPES:
    for mode in MODES:
        plot_metric_bars(table, "mrr", "MRR", element_type, mode,
                         EVALUATION / "plots" / f"mrr_{element_type}_{mode}.png")
        plot_metric_bars(table, "map", "MAP", element_type, mode,
                         EVALUATION / "plots" / f"map_{element_type}_{mode}.png")
        plot_metric_bars(table, "median_rank", "Median rank", element_type, mode,
                         EVALUATION / "plots" / f"median_rank_{element_type}_{mode}.png")
        plot_metric_bars(table, "mean_rank", "Mean rank", element_type, mode,
                 EVALUATION / "plots" / f"mean_rank_{element_type}_{mode}.png")

# save the table
columns = list(table[0].keys())
with open(EVALUATION / "evaluation_results.csv", "w", encoding="utf-8", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=columns)
    writer.writeheader()
    for line in table:
        rounded = {}
        for key, value in line.items():
            if isinstance(value, float):
                rounded[key] = round(value, 3)
            else:
                rounded[key] = value
        writer.writerow(rounded)

# print the table
print(f"{'version':20} {'type':9} {'mode':8} {'method':10} {'n':>3} "
        f"{'H@1':>5} {'H@3':>5} {'H@5':>5} {'H@10':>5} {'MRR':>5} {'MAP':>5} {'medRk':>5}")
for line in table:
    print(f"{line['version']:20} {line['type']:9} {line['mode']:8} {line['method']:10} {line['n_elements']:>3} "
            f"{line['hits@1']:5.2f} {line['hits@3']:5.2f} {line['hits@5']:5.2f} {line['hits@10']:5.2f} "
            f"{line['mrr']:5.2f} {line['map']:5.2f} {line['median_rank']:5.1f}")