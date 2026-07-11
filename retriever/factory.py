"""
retriever.factory — pick a retriever by settings.retrieval_mode.

Building block switch:
    RETRIEVAL_MODE=vector  -> VectorRetriever   (legacy default, unchanged)
    RETRIEVAL_MODE=tree    -> TreeRetriever      (PageIndex, vectorless)
    RETRIEVAL_MODE=hybrid  -> HybridRetriever    (tree first, vector fallback)

Every retriever exposes the same .retrieve(query, top_k) -> list[HadithResult],
so agents/judge.py and search.py don't care which one is active.
"""

from config import settings
from hadith.models import HadithResult


def get_retriever(mode: str = None):
    mode = (mode or settings.retrieval_mode).lower()

    if mode == "tree":
        from retriever.tree import TreeRetriever
        return TreeRetriever()
    if mode == "hybrid":
        return HybridRetriever()
    # default / "vector"
    from retriever.vector.retriever import VectorRetriever
    return VectorRetriever()


class HybridRetriever:
    """
    Try tree retrieval first; if it returns nothing (or too few), top up with
    vector results. Deduplicates by hadith id. Fully optional building block.
    """

    def __init__(self):
        from retriever.tree import TreeRetriever
        from retriever.vector.retriever import VectorRetriever

        self.tree = TreeRetriever()
        self.vector = VectorRetriever()

    def retrieve(self, query: str, top_k: int = None) -> list[HadithResult]:
        top_k = top_k or settings.n_results
        results = self.tree.retrieve(query, top_k=top_k)

        if len(results) < top_k:
            seen = {r.record.id for r in results}
            for r in self.vector.retrieve(query, top_k=top_k):
                if r.record.id not in seen:
                    results.append(r)
                    seen.add(r.record.id)
                if len(results) >= top_k:
                    break
        return results[:top_k]
