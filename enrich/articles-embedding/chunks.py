import json
import math
import re
from pathlib import Path


"""Splits the long article texts of Fedlex and EUR-Lex into smaller chunks for the
   embeddings. Each article keeps all its fields, and gets a "chunks" list with its
   pieces of text. A short article gets a single chunk with its whole text, so every
   article can be embedded the same way, through its chunks """


CURRENT_FOLDER = Path(__file__).resolve().parents[0]
PROJECT_ROOT = Path(__file__).resolve().parents[2]

FEDLEX_JSON = PROJECT_ROOT / "legal-data" / "Fedlex" / "json"
EURLEX_JSON = PROJECT_ROOT / "legal-data" / "EUR-Lex" / "json"

FILES = [
    (FEDLEX_JSON / "fedlex_articles_text.json", FEDLEX_JSON / "fedlex_articles_chunks.json"),
    (EURLEX_JSON / "eurlex_articles_text.json", EURLEX_JSON / "eurlex_articles_chunks.json"),
]


MAX_WORDS = 200

# A chunk smaller than this is merged with the previous chunk of the same article,
# when the result stays within MAX_WORDS
MIN_WORDS = 50


def load_json(json_file):
    with open(json_file, encoding="utf-8") as f:
        data = json.load(f)
    return data


def count_words(text):
    return len(text.split())


def split_long_line(line):

    """  Splits a line (one paragraph) that is longer than MAX_WORDS into pieces of at
       most MAX_WORDS words: first at the end of sentences, then, for a sentence that
       is still too long, every MAX_WORDS words """

    sentences = re.split(r"(?<=[.;:])\s+", line)

    pieces = []
    for sentence in sentences:
        words = sentence.split()

        if len(words) <= MAX_WORDS:
            pieces.append(sentence)
            continue

        # Sentence still too long: cut it every MAX_WORDS words
        for start in range(0, len(words), MAX_WORDS):
            pieces.append(" ".join(words[start:start + MAX_WORDS]))

    return pieces


def split_text(text):

    """  Splits a text into chunks of at most MAX_WORDS words, of about the same size,
    #  without cutting a paragraph or a list item when possible """

    total_words = count_words(text)
    if total_words == 0:
        return []

    # Short text : a single chunk
    if total_words <= MAX_WORDS:
        return [text]

    # Units of text
    units = []
    for line in text.split("\n"):
        if count_words(line) <= MAX_WORDS:
            units.append(line)
        else:
            for piece in split_long_line(line):
                units.append(piece)

    # Target size of a chunk
    number_of_chunks = math.ceil(total_words / MAX_WORDS)
    target_words = total_words / number_of_chunks

    # Group the units into chunks
    chunks = []
    current = []        # units of the chunk being built
    current_words = 0

    for unit in units:
        unit_words = count_words(unit)

        too_big_for_target = current_words + unit_words > target_words
        too_big_for_max = current_words + unit_words > MAX_WORDS

        # Start a new chunk if the current one is already full
        if current and (too_big_for_max or (too_big_for_target and current_words >= target_words / 2)):
            chunks.append("\n".join(current))
            current = []
            current_words = 0

        current.append(unit)
        current_words += unit_words

    if current:
        chunks.append("\n".join(current))

    # Merge small chunks with the previous one when the result is not too big
    merged = []
    for chunk in chunks:
        if merged:
            previous = merged[-1]
            small = count_words(chunk) < MIN_WORDS
            fits = count_words(previous) + count_words(chunk) <= MAX_WORDS
            if small and fits:
                merged[-1] = previous + "\n" + chunk
                continue
        merged.append(chunk)

    return merged


def chunk_articles(input_file, output_file):

    data = load_json(input_file)

    articles = 0
    split_articles = 0
    chunks_total = 0

    for law in data.values():
        for article in law["articles"].values():

            pieces = split_text(article["text"])

            chunks = []
            for i, piece in enumerate(pieces, start=1):
                chunks.append({
                    "uri": f"{article['uri']}/chunk_{i}",
                    "number": i,
                    "text": piece,
                    "words": count_words(piece),
                })

            article["chunks"] = chunks

            articles += 1
            chunks_total += len(chunks)
            if len(chunks) > 1:
                split_articles += 1

    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print(f"{input_file.name} : {articles} articles, {split_articles} split, "
          f"{chunks_total} chunks -> {output_file.name}")


for input_file, output_file in FILES:
    chunk_articles(input_file, output_file)