"""
Run retrieval methods over a question set and save every result.

    python -m eval.run --set dev  --methods tree          # tuning
    python -m eval.run --set test                         # final: all methods

Writes results/<set>/<method>.json. Then: python -m eval.report --set test
"""

import argparse
import json
import time
from pathlib import Path

from eval.metrics import first_hit_rank
from retriever.corpus import Corpus
from retriever.factory import METHODS, get_retriever

ROOT = Path(__file__).resolve().parent.parent
TOP_K = 10


def load_questions(name: str) -> list[dict]:
    path = ROOT / "eval" / f"goldset_{name}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def run_method(method: str, questions: list[dict], corpus: Corpus) -> list[dict]:
    retriever = get_retriever(method, corpus)
    book_of = {}
    for h in corpus.hadiths:
        book_of.setdefault(h.hadith_number, h.book_number)

    records = []
    for item in questions:
        start = time.time()
        results = retriever.retrieve(item["q"], TOP_K)
        seconds = time.time() - start
        numbers = [int(r.record.number) for r in results]
        record = item | {
            "retrieved": numbers,
            "rank": first_hit_rank(numbers, item["gold_numbers"]),
            "seconds": round(seconds, 3),
        }
        trace = getattr(retriever, "last_trace", None)
        if trace:
            # Wall time is near zero when LLM replies come from the cache, so use
            # whichever is larger: wall time or the originally recorded LLM time.
            record["seconds"] = round(max(seconds, trace["llm_seconds"]), 2)
            record["trace"] = trace
            gold_books = {book_of[n] for n in item["gold_numbers"]}
            record["book_correct"] = bool(gold_books & {b["number"] for b in trace["books"]})
        records.append(record)
        print(f"  {item['id']} rank={record['rank']} {record['seconds']}s  {item['q'][:60]}", flush=True)
    return records


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--set", choices=["dev", "test"], default="dev")
    parser.add_argument("--methods", nargs="+", choices=METHODS, default=METHODS)
    args = parser.parse_args()

    corpus, questions = Corpus(), load_questions(args.set)
    out_dir = ROOT / "results" / args.set
    out_dir.mkdir(parents=True, exist_ok=True)
    for method in args.methods:
        print(f"{method} on {args.set} ({len(questions)} questions)")
        records = run_method(method, questions, corpus)
        (out_dir / f"{method}.json").write_text(
            json.dumps(records, ensure_ascii=False, indent=1), encoding="utf-8"
        )


if __name__ == "__main__":
    main()
