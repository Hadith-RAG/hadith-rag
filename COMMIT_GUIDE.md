# Git Commit Guide

A step-by-step guide to committing this work in clean, logical chunks. The changes map to the
five roadmap phases, so we commit them the same way — each commit is self-contained and tells a
story in the history.

> **You are on `main`.** For an open-source project it's good practice to do this work on a
> feature branch and open a PR. Step 1 below creates that branch. If you'd rather commit straight
> to `main`, skip Step 1.

---

## 0. What's in the working tree

**Modified (non-breaking edits to existing files):**
```
.example.env  .gitignore  README.md
agents/judge.py  config.py
hadith/__init__.py  hadith/llm.py  hadith/models.py
search.py
```

**New (untracked):**
```
ROADMAP.md  IMPLEMENTATION.md  COMMIT_GUIDE.md
seed/            (clean.py slugs.py fetch.py validate.py run.py build_tree.py __init__.py)
retriever/factory.py
retriever/tree/  (corpus.py search.py __init__.py)
eval/            (goldset.jsonl metrics.py run.py report.py __init__.py)
```

**Intentionally NOT committed** (gitignored, regenerable): `data/*.jsonl`, `data/*.json`,
`results/`.

---

## 1. Create a feature branch (recommended)

```bash
git checkout -b feature/pageindex-and-eval
```

---

## 2. Commit in logical chunks

Commit in this order so each commit builds on the last and the history reads as the plan → the
building blocks → the docs.

### Commit 1 — Roadmap & shared model changes (the foundation)

```bash
git add ROADMAP.md config.py hadith/models.py hadith/__init__.py hadith/llm.py
git commit -m "feat: add roadmap, structured Hadith/TreeNode models, and config switches

- ROADMAP.md: PageIndex + evaluation strategy
- Hadith and TreeNode dataclasses (additive; legacy models untouched)
- config: RETRIEVAL_MODE, data paths, tree knobs, UTF-8 console fix
- llm: lazy ollama import so non-LLM modules import cleanly

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

### Commit 2 — Phase A + B: clean seed pipeline & tree builder

```bash
git add seed/
git commit -m "feat(seed): clean-seeding pipeline with slug chain and PageIndex tree

- clean: strip HTML, parse narrator, normalize text
- slugs: single source of truth for slug/reference/node-id chain
- fetch: data.py (offline) and sunnah.com API source adapters
- validate: integrity gate (unique ids, non-empty text, Sahih grade)
- run: fetch -> clean -> validate -> data/bukhari.hadiths.jsonl
- build_tree: book/chapter tree + books manifest (LLM-free summaries)

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

### Commit 3 — Phase C: vectorless tree retrieval + mode switch

```bash
git add retriever/tree/ retriever/factory.py search.py agents/judge.py
git commit -m "feat(retriever): PageIndex-style vectorless tree retrieval + hybrid switch

- retriever/tree: LLM reasons book -> chapter -> hadiths (with lexical fallback)
- factory: get_retriever() by RETRIEVAL_MODE (vector|tree|hybrid)
- search.py: select retriever via factory, richer citations (reference + URL)
- judge: pass through canonical reference when present (non-breaking)

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

### Commit 4 — Phase D: evaluation harness

```bash
git add eval/
git commit -m "feat(eval): accuracy harness with goldset, metrics, and head-to-head report

- goldset.jsonl: curated Q -> gold hadith pairs
- metrics: Hit@k, MRR, book-routing accuracy
- run: evaluate a method over the goldset -> results/
- report: aggregate methods into a Markdown table

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

### Commit 5 — Docs & housekeeping

```bash
git add README.md IMPLEMENTATION.md COMMIT_GUIDE.md .gitignore .example.env
git commit -m "docs: document building blocks, add implementation & commit guides

- README: new 'Building Blocks' section (seed/tree/modes/eval)
- IMPLEMENTATION.md: what/why/how-to-run
- COMMIT_GUIDE.md: this guide
- gitignore: ignore regenerable data/ and results/
- example.env: document RETRIEVAL_MODE and tree knobs

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## 3. Verify before pushing

```bash
git log --oneline -5          # confirm the 5 commits
git status                    # should be clean (data/ and results/ ignored)
```

Optional offline smoke test that nothing is broken:
```bash
python -m seed.run --source data && python -m seed.build_tree && python -m eval.run --method tree --no-llm
```

---

## 4. Push & open a PR

```bash
git push -u origin feature/pageindex-and-eval
```

Then open a PR on GitHub (or `gh pr create`). Suggested PR description:

```
## Summary
Adds three opt-in building blocks alongside the existing vector pipeline:
1. Clean-seeding pipeline with a proper slug/reference chain (data/*.jsonl)
2. PageIndex-style vectorless, reasoning-based tree retrieval
3. An accuracy evaluation harness (Hit@k, MRR, book-routing) with a report

The default behavior is unchanged (RETRIEVAL_MODE=vector). See ROADMAP.md for
strategy and IMPLEMENTATION.md for what/why/how-to-run.

## Testing
- python -m seed.run --source data
- python -m seed.build_tree
- python -m eval.run --method tree --no-llm && python -m eval.report
```

---

## 5. If you prefer ONE single commit instead

```bash
git add -A
git commit -m "feat: PageIndex vectorless retrieval, clean seeding, and eval harness

Adds opt-in building blocks (seed/, retriever/tree/, eval/) alongside the
existing vector pipeline. Default behavior unchanged (RETRIEVAL_MODE=vector).
See ROADMAP.md and IMPLEMENTATION.md.

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## 6. Handy git reference

| Goal | Command |
| --- | --- |
| See what's staged vs not | `git status` |
| See the actual diff | `git diff` (unstaged) · `git diff --staged` |
| Unstage a file | `git restore --staged <file>` |
| Discard a change (careful) | `git restore <file>` |
| Amend the last commit message | `git commit --amend` |
| Undo last commit, keep changes | `git reset --soft HEAD~1` |
| List branches | `git branch` |
| Switch back to main | `git checkout main` |

> **Note on `data/` and `results/`:** they are gitignored on purpose — they're regenerable from
> `seed/` and `eval/`. If you *want* to ship the seeded corpus (e.g. so users don't need the
> API), remove the `data/*.jsonl` and `data/*.json` lines from `.gitignore`, then
> `git add data/` in Commit 2.
