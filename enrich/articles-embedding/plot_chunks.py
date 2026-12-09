import json
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt


CURRENT_FOLDER = Path(__file__).resolve().parents[0]
PROJECT_ROOT = Path(__file__).resolve().parents[2]

FEDLEX_CHUNKS = PROJECT_ROOT / "legal-data" / "Fedlex" / "json" / "fedlex_articles_chunks.json"
EURLEX_CHUNKS = PROJECT_ROOT / "legal-data" / "EUR-Lex" / "json" / "eurlex_articles_chunks.json"

OUTPUT_PNG = CURRENT_FOLDER / "chunks_length.png"

COLORS = {"Fedlex": "#f43030", "EUR-Lex": "#308cf4"}

# Show the share of chunks (True) or the number of chunks (False)
SHOW_PERCENT = False

EDGES = [1, 25, 50, 100, 200, 400, 800, 1600, 3200, np.inf]
LABELS = ["1–24", "25–49", "50–99", "100–199", "200–399", "400–799", "800–1599", "1600–3199", "3200+"]


def load_json(json_file):
    with open(json_file, encoding="utf-8") as f:
        data = json.load(f)
    return data


def get_chunks_lengths(chunks_file):

    lengths = {}

    data = load_json(chunks_file)
    for law in data.values():
        for article in law["articles"].values():
            if article.get("quoted"):
                continue  # inglore the quotes section

            for chunk in article["chunks"]:
                lengths[chunk["uri"]] = chunk["words"]

    return lengths


def plot_chunks_size():

    fedlex_chunks = get_chunks_lengths(FEDLEX_CHUNKS)
    eurlex_chunks = get_chunks_lengths(EURLEX_CHUNKS)

    lengths_by_source = {"Fedlex": fedlex_chunks, "EUR-Lex": eurlex_chunks}

    x = np.arange(len(LABELS))
    bar_width = 0.4

    fig, ax = plt.subplots(figsize=(11, 5.5))

    for i, source in enumerate(lengths_by_source):
        words = list(lengths_by_source[source].values())

        # Share of the chunks of this source in each length class
        counts, _ = np.histogram(words, bins=EDGES)

        if SHOW_PERCENT:
            heights = counts / len(words) * 100
        else:
            heights = counts

        # Fedlex on the left of each class, EUR-Lex on the right
        positions = x - bar_width / 2 + i * bar_width
        label = f"{source} ({len(words)} chunks, median {np.median(words):.0f} words)"
        ax.bar(positions, heights, width=bar_width * 0.95, color=COLORS[source], label=label)

    ax.set_xticks(x)
    ax.set_xticklabels(LABELS)
    ax.set_xlabel("Length of the chunk (number of words)")
    if SHOW_PERCENT:
        ax.set_ylabel("Share of the chunks of the source")
    else:
        ax.set_ylabel("Number of chunks")
    ax.set_title("Length of the chunks : FEDLEX vs EUR-LEX", loc="left")
    ax.yaxis.grid(True, color="#e5e5e5")
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(frameon=False)

    fig.tight_layout()
    fig.savefig(OUTPUT_PNG, dpi=150)
    plt.show()


plot_chunks_size()