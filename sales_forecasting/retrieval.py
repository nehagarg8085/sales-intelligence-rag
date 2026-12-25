"""Rank short, reviewed sales guides within one approved topic using BM25."""

import json
import math
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

COMMON = {"the", "and", "how", "what", "for", "with", "from", "can", "all", "are", "does"}


@lru_cache
def passages():
    path = Path(__file__).with_name("guidance.json")
    return json.loads(path.read_text(encoding="utf-8"))


def tokens(text):
    return re.findall(r"[a-z]{3,}", text.casefold())


# Diagram 15 | Retrieve a relevant paragraph from the approved sales guide
# flowchart LR
#   A["Question words"] --> C["Score word matches"]
#   B["Passages on this topic"] --> C
#   C --> D["Prefer informative terms"]
#   D --> E["Return text and source ID"]
# End diagram
def retrieve(question, topic):
    documents = []
    counts = []
    frequency = Counter()
    total_length = 0
    for item in passages():
        if item["topic"] == topic:
            words = tokens(item["text"])
            documents.append(item)
            counts.append(Counter(words))
            frequency.update(set(words))
            total_length += len(words)
    if not documents:
        raise ValueError("Unknown guidance topic")

    size = len(documents)
    average_length = total_length / size
    search_words = set(tokens(question)) - COMMON
    best_score = -1
    best = None
    for index, terms in enumerate(counts):
        # A word shared by nearly every passage carries less information.
        length_penalty = 1.2 * (0.25 + 0.75 * sum(terms.values()) / average_length)
        score = 0
        for word in sorted(search_words):
            matches = terms[word]
            shared = frequency[word]
            weight = math.log(1 + (size - shared + 0.5) / (shared + 0.5))
            score += weight * matches * 2.2 / (matches + length_penalty)
        if score > best_score:
            best_score = score
            best = documents[index]
    return best
