import csv
import json
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt

CURRENT_FOLDER = Path(__file__).resolve().parents[0]
PROJECT_ROOT = Path(__file__).resolve().parents[2]

FEDLEX_ARTICLES_TEXT = PROJECT_ROOT / "legal-data" / "Fedlex" / "json" / "fedlex_articles_text.json"
EURLEX_ARTICLES_TEXT = PROJECT_ROOT / "legal-data" / "EUR-Lex" / "json" / "eurlex_articles_text.json"

OUTPUT_PNG = CURRENT_FOLDER / "articles_length_amounts.png"

COLORS = {"Fedlex": "#f43030", "EUR-Lex": "#308cf4"}


# Length classes (number of words)
EDGES = [1, 25, 50, 100, 200, 400, 800, 1600, 3200, np.inf]

# Show the share of articles (True) or the number of articles (False) 
SHOW_PERCENT = True


def load_json(json_file):
    with open(json_file, encoding="utf-8") as f:
        data = json.load(f)
    return data


def get_articles_lengths(articles_file):

    """Number of words of every article, as {article uri: number of words}.
       Repealed articles have no text and are left out. """

    lengths = {}
    repealed = 0

    data = load_json(articles_file)
    for law in data.values():
        for article in law["articles"].values():
            if article.get("quoted"):       # skipping the refs in EUR-LEX
                continue

            uri = article["uri"]
            text = article["text"]

            text_size = len(text.split())
            if text_size == 0:
                repealed += 1
                continue

            lengths[uri] = text_size

    if repealed:
        print(f"{articles_file.name} : {repealed} repealed articles without text left out")

    return lengths


def print_summary(name, lengths):

    """  Short summary of the lengths of one source """

    values = np.array(list(lengths.values()))
    print(f"{name:8} {len(values):4} articles | "
          f"min {values.min():5} | median {np.median(values):6.0f} | "
          f"mean {values.mean():6.0f} | max {values.max():6} words")


def bin_labels():

    """  Text of each length class: "1–24", "25–49" etc. """

    labels = []
    for i in range(len(EDGES) - 1):
        low = EDGES[i]
        high = EDGES[i + 1]
        if np.isinf(high):
            labels.append(f"{low}+")
        else:
            labels.append(f"{low}–{high - 1}")
    return labels


def plot_text_size():

    """ Plotting """

    fedlex_art = get_articles_lengths(FEDLEX_ARTICLES_TEXT)
    eurlex_art = get_articles_lengths(EURLEX_ARTICLES_TEXT)

    lengths_by_source = {"Fedlex": fedlex_art, "EUR-Lex": eurlex_art}

    for source, lengths in lengths_by_source.items():
        print_summary(source, lengths)


    sources = ("Fedlex", "EUR-Lex")
    labels = bin_labels()
    x = np.arange(len(labels))       # one position per length class
    bar_width = 0.38                 # two bars per class, with a small gap between them

    fig, ax = plt.subplots(figsize=(11, 5.5))

    for i, source in enumerate(sources):
        values = np.array(list(lengths_by_source[source].values()))

        # Number of articles in each length class
        counts, _ = np.histogram(values, bins=EDGES)

        if SHOW_PERCENT:
            heights = counts / len(values) * 100
        else:
            heights = counts


        offset = (i - 0.5) * (bar_width + 0.02)
        ax.bar(x + offset, heights, width=bar_width, color=COLORS[source],
               label=f"{source} ({len(values)} articles, median {np.median(values):.0f} words)")


        for position, height in zip(x + offset, heights):
            if height >= 1:
                text = f"{height:.0f}%" if SHOW_PERCENT else f"{height:.0f}"
                ax.text(position, height + 0.4, text, ha="center", va="bottom",
                        fontsize=8, color="#555555")

    # Axes and labels
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_xlabel("Length of the article (number of words)")
    if SHOW_PERCENT:
        ax.set_ylabel("Share of the articles of the source ")
    else:
        ax.set_ylabel("Number of articles")
    ax.set_title("Length of the article texts : FEDLEX and EUR-LEX", loc="left")

    # Light horizontal grid behind the bars with no frame on the top and right
    ax.yaxis.grid(True, color="#e5e5e5", linewidth=0.8)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    ax.legend(frameon=False, loc="upper right")
    fig.tight_layout()
    fig.savefig(OUTPUT_PNG, dpi=150)
    print(f"\nSaved the chart to {OUTPUT_PNG}")
    plt.show()


plot_text_size()