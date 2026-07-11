"""
eval.run — run a retrieval method over the goldset and dump per-query results.

Usage:
    python -m eval.run --method tree
    python -m eval.run --method vector
    python -m eval.run --method hybrid
    python -m eval.run --method tree --no-llm   # tree lexical fallback (no Ollama)

Output:
    results/<method>_results.json   (MemoryData-style layout)
"""

import argparse
import json
import time
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import config  # noqa: F401 — UTF-8 console fix
from config import settings
from eval import metrics

GOLDSET_PATH = PROJECT_ROOT / "eval" / "goldset.jsonl"
RESULTS_DIR = PROJECT_ROOT / "results"


def load_goldset() -> list[dict]:
    with open(GOLDSET_PATH, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def make_retriever(method: str, use_llm: bool):
    if method == "tree":
        from retriever.tree import TreeRetriever
        return TreeRetriever(use_llm=use_llm)
    if method == "hybrid":
        from retriever.factory import HybridRetriever
        return HybridRetriever()
    if method == "vector":
        from retriever.vector.retriever import VectorRetriever
        return VectorRetriever()
    raise ValueError(f"unknown method: {method}")


def gold_book_for(gold_numbers, corpus):
    """Best-effort correct-book lookup for book-routing accuracy (tree only)."""
    if corpus is None:
        return None
    for n in gold_numbers:
        h = corpus.by_number.get(n)
        if h and h.book_number is not None:
            return h.book_number
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--method", choices=["tree", "vector", "hybrid"], default="tree")
    parser.add_argument("--k", type=int, default=settings.n_results)
    parser.add_argument("--no-llm", action="store_true", help="tree lexical fallback")
    args = parser.parse_args()

    goldset = load_goldset()
    retriever = make_retriever(args.method, use_llm=not args.no_llm)

    # Corpus is only needed for book-routing accuracy on the tree method.
    corpus = getattr(retriever, "corpus", None)

    per_query = []
    print(f"Running method='{args.method}' over {len(goldset)} queries (k={args.k})...")
    for i, item in enumerate(goldset, 1):
        q = item["q"]
        gold = item["gold_numbers"]

        t0 = time.time()
        results = retriever.retrieve(q, top_k=args.k)
        latency = time.time() - t0

        retrieved_numbers = [int(r.record.number) for r in results]

        # Book-routing accuracy: did the tree pick the correct book?
        book_correct = None
        trace = getattr(retriever, "last_trace", None)
        if trace and corpus is not None:
            gb = gold_book_for(gold, corpus)
            if gb is not None:
                from seed.slugs import book_node_id
                book_correct = book_node_id(gb) in trace.get("books", [])

        per_query.append(
            {
                "q": q,
                "gold_numbers": gold,
                "retrieved_numbers": retrieved_numbers,
                "book_correct": book_correct,
                "latency_s": round(latency, 3),
                "trace": trace if trace else None,
            }
        )
        hit = metrics.hit_at_k(retrieved_numbers, gold, args.k)
        print(f"  [{i}/{len(goldset)}] hit@{args.k}={hit}  {q[:50]}")

    summary = metrics.aggregate(per_query, k=args.k)
    summary["method"] = args.method

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out = RESULTS_DIR / f"{args.method}_results.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"summary": summary, "per_query": per_query}, f, ensure_ascii=False, indent=2)

    print("\n--- Summary ---")
    for k, v in summary.items():
        print(f"  {k}: {v}")
    print(f"\nWrote {out.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
