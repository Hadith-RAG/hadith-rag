"""
eval.report — aggregate all results/*_results.json into a head-to-head table.

Usage:
    python -m eval.report              # prints Markdown table
    python -m eval.report --write      # also writes results/REPORT.md

Run the methods first:
    python -m eval.run --method vector
    python -m eval.run --method tree
"""

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import config  # noqa: F401 — UTF-8 console fix

RESULTS_DIR = PROJECT_ROOT / "results"

COLUMNS = ["method", "queries", "hit@1", "hit@3", "mrr", "book_accuracy", "avg_latency_s"]


def load_summaries() -> list[dict]:
    summaries = []
    for p in sorted(RESULTS_DIR.glob("*_results.json")):
        with open(p, encoding="utf-8") as f:
            summaries.append(json.load(f).get("summary", {}))
    return summaries


def fmt(v):
    return "—" if v is None else str(v)


def build_table(summaries: list[dict]) -> str:
    # Normalize hit@k key name across differing k values.
    def get(s, col):
        if col == "hit@3":
            return s.get("hit@3", s.get(f"hit@{s.get('queries','')}", None)) or next(
                (s[k] for k in s if k.startswith("hit@") and k != "hit@1"), None
            )
        return s.get(col)

    header = "| " + " | ".join(COLUMNS) + " |"
    sep = "| " + " | ".join("---" for _ in COLUMNS) + " |"
    rows = []
    for s in summaries:
        rows.append("| " + " | ".join(fmt(get(s, c)) for c in COLUMNS) + " |")
    return "\n".join([header, sep, *rows])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()

    summaries = load_summaries()
    if not summaries:
        print("No results found. Run: python -m eval.run --method <tree|vector>")
        return

    table = build_table(summaries)
    md = f"# HadithRAG — Retrieval Accuracy Report\n\n{table}\n"
    print(md)

    if args.write:
        out = RESULTS_DIR / "REPORT.md"
        out.write_text(md, encoding="utf-8")
        print(f"Wrote {out.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
