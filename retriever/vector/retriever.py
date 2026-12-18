"""Vector search: exact cosine similarity over all hadith embeddings."""

import numpy as np

from hadith.models import HadithResult
from retriever.corpus import Corpus
from retriever.vector.embed import QUERY, embed
from retriever.vector.ingest import vectors_path


class VectorRetriever:
    def __init__(self, corpus: Corpus):
        self.corpus = corpus
        path = vectors_path()
        if not path.exists():
            raise FileNotFoundError(f"{path} not found. Run: python -m retriever.vector.ingest")
        self.vectors = np.load(path)
        if len(self.vectors) != len(corpus.hadiths):
            raise ValueError(f"{path} does not match the corpus. Delete it and re-run ingest.")
        self._last = ("", None)  # the same question is embedded once, not per method

    def similarities(self, query: str) -> np.ndarray:
        if self._last[0] != query:
            self._last = (query, self.vectors @ embed([query], QUERY)[0])
        return self._last[1]

    def retrieve(self, query: str, top_k: int, only: np.ndarray = None) -> list[HadithResult]:
        """`only` restricts the search to these corpus positions."""
        sims = self.similarities(query)
        pool = np.arange(len(sims)) if only is None else only
        best = pool[np.argsort(-sims[pool], kind="stable")[:top_k]]
        return [HadithResult(self.corpus.hadiths[i].to_record(), float(sims[i])) for i in best]
