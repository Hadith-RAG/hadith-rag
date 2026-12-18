"""
Embed every hadith (with its book and chapter title) into data/vectors.npy.

    python -m retriever.vector.ingest

Progress is saved every few batches, so an interrupted run continues.
"""

import time
from pathlib import Path

import numpy as np

from config import settings
from retriever.corpus import Corpus
from retriever.vector.embed import DOCUMENT, embed

BATCH = 16
MAX_CHARS = 6000  # stay inside the model's 2,048-token window


def vectors_path() -> Path:
    return Path(settings.hadiths_path).parent / "vectors.npy"


def ingest() -> None:
    docs = [d[:MAX_CHARS] for d in Corpus().documents(context=True)]
    path = vectors_path()
    partial = path.with_suffix(".partial.npy")
    done = np.load(partial) if partial.exists() else np.zeros((0, 0), np.float32)
    chunks, n, start = ([done] if len(done) else []), len(done), time.time()

    while n < len(docs):
        chunks.append(embed(docs[n : n + BATCH], DOCUMENT))
        n += len(chunks[-1])
        if (n // BATCH) % 20 == 0 or n == len(docs):
            chunks = [np.vstack(chunks)]
            np.save(partial, chunks[0])
            print(f"  {n}/{len(docs)}  {time.time() - start:.0f}s", flush=True)
    partial.replace(path)
    print(f"SUCCESS: {n} vectors -> {path}")


if __name__ == "__main__":
    ingest()
