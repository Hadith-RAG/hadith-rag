"""
Compare every method that has results and write results/<set>/REPORT.md.

    python -m eval.report --set test
"""

import argparse
import json
from pathlib import Path

from eval.metrics import CUTOFFS, bootstrap_ci, first_hit_rank, hit_at, mean, permutation_p, reciprocal_rank
from eval.run import load_questions
from retriever.factory import METHODS

ROOT = Path(__file__).resolve().parent.parent
BASELINE = "keyword"


def load(set_name: str) -> dict[str, list[dict]]:
    """
    method -> records, keeping only questions that have an answer.

    Ranks are recomputed from the current answer key, so correcting the key does not
    require running the models again.
    """
    gold = {q["id"]: q["gold_numbers"] for q in load_questions(set_name)}
    out = {}
    for method in METHODS:
        path = ROOT / "results" / set_name / f"{method}.json"
        if path.exists():
            records = json.loads(path.read_text(encoding="utf-8"))
            for r in records:
                r["gold_numbers"] = gold[r["id"]]
                r["rank"] = first_hit_rank(r["retrieved"], r["gold_numbers"])
            out[method] = [r for r in records if r["gold_numbers"]]
    return out


def table(header: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + " --- |" * len(header)]
    return "\n".join(lines + ["| " + " | ".join(r) + " |" for r in rows])


def pct(x: float) -> str:
    return f"{100 * x:.0f}%"


def p_text(p: float) -> str:
    return "<0.001" if p < 0.001 else f"{p:.3f}"


def overall(runs: dict) -> str:
    rows = []
    for method, records in runs.items():
        ranks = [r["rank"] for r in records]
        hit3 = [hit_at(r, 3) for r in ranks]
        rr = [reciprocal_rank(r) for r in ranks]
        (lo3, hi3), (lo, hi) = bootstrap_ci(hit3), bootstrap_ci(rr)
        rows.append(
            [method]
            + [pct(mean([hit_at(r, k) for r in ranks])) for k in CUTOFFS]
            + [f"{pct(lo3)}-{pct(hi3)}", f"{mean(rr):.2f}", f"{lo:.2f}-{hi:.2f}"]
            + [f"{mean([r['seconds'] for r in records]):.2f}"]
        )
    header = ["Method", *(f"Hit@{k}" for k in CUTOFFS), "Hit@3 95% CI", "MRR", "MRR 95% CI", "Sec/query"]
    return table(header, rows)


def versus_baseline(runs: dict) -> str:
    base = [reciprocal_rank(r["rank"]) for r in runs[BASELINE]]
    rows = []
    for method, records in runs.items():
        if method == BASELINE:
            continue
        rr = [reciprocal_rank(r["rank"]) for r in records]
        wins = sum(a > b for a, b in zip(rr, base))
        losses = sum(a < b for a, b in zip(rr, base))
        rows.append([method, f"{mean(rr) - mean(base):+.2f}", str(wins), str(losses), p_text(permutation_p(rr, base))])
    return table(["Method", "MRR difference", "Better on", "Worse on", "p"], rows)


def by_type(runs: dict) -> str:
    types = list(dict.fromkeys(r["type"] for r in next(iter(runs.values()))))
    count = {t: sum(r["type"] == t for r in next(iter(runs.values()))) for t in types}
    rows = [
        [m] + [pct(mean([hit_at(r["rank"], 3) for r in records if r["type"] == t])) for t in types]
        for m, records in runs.items()
    ]
    return table(["Method (Hit@3)", *(f"{t} (n={count[t]})" for t in types)], rows)


def navigation(records: list[dict]) -> str:
    right = [r for r in records if r["book_correct"]]
    wrong = [r for r in records if not r["book_correct"]]
    fallbacks = sum(r["trace"]["fallback"] for r in records)
    lines = [
        f"- Correct book among the chosen books: {len(right)}/{len(records)} ({pct(len(right) / len(records))})",
        f"- Hit@3 when the book was right: {pct(mean([hit_at(r['rank'], 3) for r in right]))}; "
        f"when wrong: {pct(mean([hit_at(r['rank'], 3) for r in wrong]))}",
        f"- Questions where the LLM gave no usable book and everything was searched: {fallbacks}",
        "",
        "Questions where the tree chose only wrong books:",
        "",
    ]
    for r in wrong:
        chosen = ", ".join(b["title"] for b in r["trace"]["books"])
        lines.append(f"- {r['q']} -> {chosen}")
    return "\n".join(lines)


def build(set_name: str) -> str:
    runs = load(set_name)
    if not runs:
        raise SystemExit(f"No results. Run: python -m eval.run --set {set_name}")
    n = len(next(iter(runs.values())))
    parts = [f"# Retrieval results: {set_name} set ({n} answerable questions)", overall(runs)]
    if BASELINE in runs and len(runs) > 1:
        parts += [f"## Compared with `{BASELINE}` (paired permutation test on MRR)", versus_baseline(runs)]
    parts += ["## By question type", by_type(runs)]
    if "tree" in runs:
        parts += ["## Tree navigation", navigation(runs["tree"])]
    return "\n\n".join(parts) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--set", choices=["dev", "test"], default="test")
    args = parser.parse_args()
    report = build(args.set)
    (ROOT / "results" / args.set / "REPORT.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
