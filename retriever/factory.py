"""
Build any retriever by name. All share .retrieve(query, top_k) -> [HadithResult].

    keyword   BM25                       vector   embedding similarity
    tree      LLM reads the table of contents and picks books (PageIndex style),
              then the same vector ranking is applied inside those books only
    hybrid    keyword + vector + tree, merged by rank

"keyword-text" indexes the hadith text alone. The others also index the book title,
chapter title and narrator.
"""

from config import settings
from hadith.models import HadithResult
from retriever.corpus import Corpus

METHODS = ["keyword-text", "keyword", "vector", "tree", "hybrid"]


class HybridRetriever:
    """Reciprocal Rank Fusion: score = sum of 1 / (60 + rank) over the methods."""

    RRF_K = 60
    POOL = 50

    def __init__(self, retrievers: list):
        self.retrievers = retrievers
        self.last_trace: dict = {}

    def retrieve(self, query: str, top_k: int) -> list[HadithResult]:
        scores, records = {}, {}
        for retriever in self.retrievers:
            for rank, r in enumerate(retriever.retrieve(query, self.POOL), 1):
                records[r.record.id] = r.record
                scores[r.record.id] = scores.get(r.record.id, 0.0) + 1 / (self.RRF_K + rank)
            self.last_trace = getattr(retriever, "last_trace", self.last_trace)
        best = sorted(scores, key=scores.get, reverse=True)[:top_k]
        return [HadithResult(records[i], scores[i]) for i in best]


def get_retriever(mode: str = None, corpus: Corpus = None):
    mode = (mode or settings.retrieval_mode).lower()
    if mode not in METHODS:
        raise ValueError(f"unknown RETRIEVAL_MODE '{mode}'. Choose from: {', '.join(METHODS)}")
    corpus = corpus or Corpus()

    if mode.startswith("keyword"):
        from retriever.keyword import KeywordRetriever
        return KeywordRetriever(corpus, context=mode == "keyword")
    if mode.startswith("vector"):
        from retriever.vector.retriever import VectorRetriever
        return VectorRetriever(corpus)
    if mode == "tree":
        from retriever.tree import TreeRetriever
        return TreeRetriever(corpus, get_retriever("vector", corpus))
    return HybridRetriever([get_retriever(m, corpus) for m in ("keyword", "vector", "tree")])
