"""Small local retrieval corpus, separate from the original customer-feedback index."""

from pathlib import Path
import json, re, math
from collections import Counter
from functools import lru_cache


@lru_cache
def passages():
    return json.loads(Path(__file__).with_name("guidance.json").read_text())


def tokens(s):
    return re.findall(r"[a-z]{3,}", s.casefold())


def retrieve(question, topic):
    docs = [r for r in passages() if r["topic"] == topic]
    if not docs:
        raise ValueError("Unknown guidance topic")
    terms = [Counter(tokens(d["text"])) for d in docs]
    query = set(tokens(question)) - {
        "the",
        "and",
        "how",
        "what",
        "for",
        "with",
        "from",
        "can",
        "all",
        "are",
        "does",
    }
    avg = sum(sum(t.values()) for t in terms) / len(terms)

    def score(pair):
        counts = pair[1]
        total = 0
        for w in query:
            f = counts[w]
            df = sum(w in t for t in terms)
            total += (
                math.log(1 + (len(terms) - df + 0.5) / (df + 0.5))
                * f
                * 2.2
                / (f + 1.2 * (0.25 + 0.75 * sum(counts.values()) / avg))
            )
        return total

    return max(zip(docs, terms), key=score)[0]
