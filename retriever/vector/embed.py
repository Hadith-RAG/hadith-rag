"""Embeddings from a local Ollama model, L2-normalised."""

import numpy as np

from config import settings
from hadith.llm import client

# nomic-embed-text is trained with these task prefixes.
DOCUMENT, QUERY = "search_document: ", "search_query: "


def embed(texts: list[str], prefix: str) -> np.ndarray:
    out = client.embed(
        model=settings.embedding_model, input=[prefix + t for t in texts],
        options={"num_thread": settings.llm_threads}, keep_alive="15m",
    )
    v = np.asarray(out["embeddings"], dtype=np.float32)
    return v / np.linalg.norm(v, axis=1, keepdims=True)
