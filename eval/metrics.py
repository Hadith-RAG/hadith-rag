"""
eval.metrics — retrieval accuracy metrics.

All functions take the retrieved hadith NUMBERS (in rank order) and the set of
gold NUMBERS, so they are independent of the retriever internals.
"""


def hit_at_k(retrieved_numbers: list[int], gold_numbers: list[int], k: int) -> int:
    """1 if any gold number appears in the top-k, else 0."""
    gold = set(gold_numbers)
    return int(any(n in gold for n in retrieved_numbers[:k]))


def reciprocal_rank(retrieved_numbers: list[int], gold_numbers: list[int]) -> float:
    """1/rank of the first gold hit (0 if none)."""
    gold = set(gold_numbers)
    for i, n in enumerate(retrieved_numbers, 1):
        if n in gold:
            return 1.0 / i
    return 0.0


def aggregate(per_query: list[dict], k: int = 3) -> dict:
    """
    Aggregate per-query records into headline metrics.

    Each record needs: retrieved_numbers (list[int]), gold_numbers (list[int]),
    and optionally book_correct (bool|None) and latency_s (float).
    """
    n = len(per_query) or 1

    hits = sum(hit_at_k(r["retrieved_numbers"], r["gold_numbers"], k) for r in per_query)
    hit1 = sum(hit_at_k(r["retrieved_numbers"], r["gold_numbers"], 1) for r in per_query)
    mrr = sum(reciprocal_rank(r["retrieved_numbers"], r["gold_numbers"]) for r in per_query)

    book_judged = [r for r in per_query if r.get("book_correct") is not None]
    book_acc = (
        sum(1 for r in book_judged if r["book_correct"]) / len(book_judged)
        if book_judged
        else None
    )

    latencies = [r.get("latency_s") for r in per_query if r.get("latency_s") is not None]
    avg_latency = sum(latencies) / len(latencies) if latencies else None

    return {
        "queries": len(per_query),
        f"hit@{k}": round(hits / n, 4),
        "hit@1": round(hit1 / n, 4),
        "mrr": round(mrr / n, 4),
        "book_accuracy": round(book_acc, 4) if book_acc is not None else None,
        "avg_latency_s": round(avg_latency, 3) if avg_latency is not None else None,
    }
