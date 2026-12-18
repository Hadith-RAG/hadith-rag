"""
BM25 keyword search: the standard baseline every other method must beat.

Also used inside tree retrieval to order hadiths once the LLM has chosen where
to look, so both methods share the same tokenizer and scoring.
"""

import math
import re
from collections import Counter, defaultdict

from hadith.models import HadithResult
from retriever.corpus import Corpus

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_APOSTROPHES = str.maketrans("", "", "'`’‘ʿʾ")
# Question words and function words: without this list, long hadiths win every
# query simply by containing "the", "what" and "did".
STOPWORDS = frozenset(
    "a about an and any are as at be been by can did do does for from had has have he her "
    "him his how i if in into is it its me my not of on or our she should so than that the "
    "their them then there these they this to was we were what when where which who whom "
    "why will with would you your".split()
)


def _stem(w: str) -> str:
    """Light suffix stripping: prayers/praying/prayed -> pray(er)."""
    for suffix in ("ings", "ing", "ied", "ies", "ed", "es", "s"):
        if w.endswith(suffix) and len(w) - len(suffix) >= 3 and not w.endswith("ss"):
            w = w[: -len(suffix)]
            return w + "y" if suffix in ("ied", "ies") else w
    return w


def tokenize(text: str) -> list[str]:
    words = _TOKEN_RE.findall(text.lower().translate(_APOSTROPHES))
    return [_stem(w) for w in words if w not in STOPWORDS]


class BM25Index:
    """Okapi BM25 over an inverted index. `scores` returns only matching docs."""

    def __init__(self, docs: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        self.lengths = []
        for i, doc in enumerate(docs):
            counts = Counter(tokenize(doc))
            self.lengths.append(sum(counts.values()))
            for term, tf in counts.items():
                self.postings[term].append((i, tf))
        self.avg_len = sum(self.lengths) / (len(docs) or 1)

    def scores(self, query: str) -> dict[int, float]:
        n, out = len(self.lengths), defaultdict(float)
        for term in set(tokenize(query)):
            posting = self.postings.get(term, ())
            idf = math.log(1 + (n - len(posting) + 0.5) / (len(posting) + 0.5))
            for i, tf in posting:
                norm = self.k1 * (1 - self.b + self.b * self.lengths[i] / self.avg_len)
                out[i] += idf * tf * (self.k1 + 1) / (tf + norm)
        return dict(out)


class KeywordRetriever:
    def __init__(self, corpus: Corpus, context: bool = False):
        self.corpus = corpus
        self.index = BM25Index(corpus.documents(context))

    def retrieve(self, query: str, top_k: int) -> list[HadithResult]:
        ranked = sorted(self.index.scores(query).items(), key=lambda t: (-t[1], t[0]))
        return [HadithResult(self.corpus.hadiths[i].to_record(), s) for i, s in ranked[:top_k]]
