# Implementation Guide — Clean Seeding, PageIndex Tree & Evaluation

> **Note (December 2026):** this records the first version (100 hadiths, ChromaDB, one book).
> It has been replaced by the full-corpus version described in `README.md`.

This document explains **what was built**, **why each decision was made**, and **how to run
and test everything**. It complements `ROADMAP.md` (the plan) — this is the "what actually
shipped" record.

> **Guiding principle:** everything new is an **opt-in building block**. The original vector
> pipeline is still the default and runs unchanged. Delete any new folder (`seed/`,
> `retriever/tree/`, `eval/`) and the original system still works.

---

## 1. Why this work exists

The project started as a vector-embedding RAG over 100 Bukhari hadiths. Four problems blocked
it from becoming a real, trustworthy Bukhari system:

| Problem | Impact |
| --- | --- |
| **Raw HTML in the text field** (`<p>\n Narrated…`) | Polluted embeddings, ugly citations, poor LLM reading |
| **Weak reference chain** (only `book` + `number`) | No proper slugs, no filtering, no scholarly citations |
| **Structure discarded** | Bukhari's meaning lives in its Book → Chapter hierarchy; embeddings threw it away |
| **No way to measure accuracy** | "Is retrieval good?" was a guess, not a number |

The core insight: **hadith data is highly structured and numbered, so "relevance" is often a
*reasoning* problem ("which chapter logically contains this?"), not a *similarity* problem.**
That is exactly what **PageIndex** (vectorless, tree-reasoning RAG) is designed for — and
Bukhari's Book/Chapter hierarchy already *is* a PageIndex tree, handed to us for free by the
sunnah.com metadata.

---

## 2. What was built (phase by phase)

### Phase A — Clean seed pipeline + slug chain

**New package: `seed/`**

| File | Responsibility |
| --- | --- |
| `seed/clean.py` | Strip HTML, decode entities, normalize whitespace, split `Narrated X:` into a `narrator` field. Pure functions, stdlib only. |
| `seed/slugs.py` | Single source of truth for the **slug / reference / node-id chain** (`bukhari/1/1`, `b01-c01-h0001`, `Sahih al-Bukhari 1`, the sunnah.com URL). |
| `seed/fetch.py` | Two source adapters with one output shape: `from_data_py()` (offline, uses existing `data.py`) and `from_api()` (paginated sunnah.com pull). |
| `seed/validate.py` | Integrity gate: no empty text, unique ids/slugs, grade == Sahih, count stats. Fails the seed on any error. |
| `seed/run.py` | Orchestrates fetch → clean → build slug chain → validate → write `data/bukhari.hadiths.jsonl`. |

**Why these choices**
- **JSONL, not `data.py`.** An 82 KB Python literal is not a datastore. JSONL is diffable,
  streamable, and language-agnostic.
- **`data.py` still works as a source.** So Phase A runs fully offline *today*, no Docker/API.
- **Slug chain centralized in one module.** The scheme (used by retrieval, citations, URLs, and
  the tree) can never drift because there is exactly one place that defines it.
- **Arabic + grade fields are optional.** The schema supports them now; you can populate later
  with no migration.

**New model: `Hadith`** (in `hadith/models.py`, additive — legacy `HadithRecord` untouched). Has
`embedding_document()` which prepends structural context (Collection → Book → Chapter →
Narrator) so "where a hadith lives" is part of the retrieval signal.

### Phase B — PageIndex tree

**New file: `seed/build_tree.py`** → `data/bukhari.tree.json` + `data/bukhari.books.json`.

Builds the Book → Chapter node tree with **cheap, LLM-free summaries** (derived from the chapter
titles a book contains). If the corpus has no book metadata (e.g. seeded from `data.py`), it
emits a single synthetic book node so the tree is **always valid and traversable**.

**Why:** the tree is the thing PageIndex reasons over. Deriving summaries from titles costs zero
LLM calls; we only upgrade to LLM summaries if the evaluation says it's needed.

**New model: `TreeNode`** (in `hadith/models.py`).

### Phase C — Vectorless tree retrieval

**New package: `retriever/tree/`**

| File | Responsibility |
| --- | --- |
| `retriever/tree/corpus.py` | Loads the JSONL + tree once; range/lookup helpers shared with eval. |
| `retriever/tree/search.py` | `TreeRetriever`: LLM picks relevant **books** → relevant **chapters** → fetch those hadiths → lexical order → top-k. Records a `last_trace` for traceability. |

**New file: `retriever/factory.py`** — `get_retriever()` returns the right retriever for
`RETRIEVAL_MODE`, plus a `HybridRetriever` (tree first, vector to fill top-k).

**Why these choices**
- **Same `.retrieve(query, top_k) -> list[HadithResult]` interface** as `VectorRetriever`, so
  `search.py` and `agents/judge.py` don't care which lane is active. Pure drop-in.
- **Keyword fallback built in.** If the LLM is unavailable or returns nothing usable, retrieval
  still works — the system degrades gracefully instead of crashing.
- **Traceability (`last_trace`).** For a religious tool, being able to say *"found in Book of
  Fasting → Chapter on what breaks the fast"* is a real feature. Eval uses it for book-accuracy.

`search.py` now selects the retriever via the factory and shows richer citations (canonical
reference + URL when available). `agents/judge.py` uses the canonical reference when present and
falls back to the legacy `[book #number]` form otherwise — non-breaking via `getattr`.

### Phase D — Evaluation harness

**New package: `eval/`** (inspired by [OpenDataBox/MemoryData](https://github.com/OpenDataBox/MemoryData) — one harness, consistent metrics, comparable runs)

| File | Responsibility |
| --- | --- |
| `eval/goldset.jsonl` | Curated Q → gold hadith-number pairs (10 to start). |
| `eval/metrics.py` | Hit@k, MRR, book-routing accuracy, aggregation. |
| `eval/run.py` | Run a method over the goldset, dump per-query records to `results/`. |
| `eval/report.py` | Aggregate all runs into a head-to-head Markdown table (`results/REPORT.md`). |

**Why:** this converts "I think PageIndex is better" into **proof**. Run the same goldset through
`vector` and `tree`, compare the numbers, decide by evidence.

### Phase E/F — Hybrid switch + supporting changes

- **`config.py`**: added `RETRIEVAL_MODE` (`vector` default), data paths, and tree knobs. Also a
  central **UTF-8 console fix** (Windows `cp1252` was crashing on Arabic / ﷺ).
- **`hadith/llm.py`**: made the `ollama` import **lazy** so modules that never call the LLM
  (tree fallback, eval) import cleanly without Ollama installed.
- **`.gitignore` / `.example.env` / `README.md`**: documented the new flags and ignored the
  regenerable `data/` and `results/` outputs.

---

## 3. What changed vs. what stayed

| Untouched (still the default) | Added (opt-in) |
| --- | --- |
| `VectorRetriever`, `chroma_db/`, `data.py` | `seed/`, `retriever/tree/`, `retriever/factory.py`, `eval/` |
| Legacy `HadithRecord` / `HadithResult` | `Hadith`, `TreeNode` (additive in same file) |
| 3-stage agentic flow (reason → route → judge) | Retriever is now chosen by `RETRIEVAL_MODE` |
| Default behavior with no `.env` changes | `RETRIEVAL_MODE=tree` / `hybrid` when you opt in |

---

## 4. How to run & test

### 4.0 Prerequisites for each part

| Task | Needs Ollama? | Needs API/Docker? |
| --- | --- | --- |
| Seed from `data.py` | No | No |
| Build tree | No | No |
| Tree retrieval (`--no-llm`) | No | No |
| Tree retrieval (LLM) | Yes | No |
| Vector retrieval | Yes | No |
| Seed from API | No | Yes |

### 4.1 Phase A — seed the clean corpus

```bash
python -m seed.run --source data     # offline, uses data.py
# or, with the sunnah.com API running (cd api && docker compose up -d):
python -m seed.run --source api
```

**Expected:** validation block with `errors: 0`, then
`SUCCESS: wrote N hadiths -> data\bukhari.hadiths.jsonl`.

**Inspect one clean record:**
```bash
python -c "import json;print(json.dumps(json.loads(open('data/bukhari.hadiths.jsonl',encoding='utf-8').readline()),indent=2,ensure_ascii=False))"
```
You should see clean `text_en` (no HTML), a parsed `narrator`, and the full slug chain.

### 4.2 Phase B — build the tree

```bash
python -m seed.build_tree
```
**Expected:** `Tree built: N book node(s), M chapter node(s)` and two files in `data/`.
With `data.py` you get the single synthetic book (correct). With API data you get the real tree.

### 4.3 Phase C — test retrieval

```bash
python -c "import config; from retriever.tree import TreeRetriever; r=TreeRetriever(use_llm=False); [print(x.record.reference, round(x.score,2), '|', x.record.text[:60]) for x in r.retrieve('reward of deeds based on intention', top_k=3)]"
```

To try the **LLM traversal** (needs Ollama running), drop `use_llm=False`.

### 4.4 Run the full app in tree mode

```bash
# PowerShell
$env:RETRIEVAL_MODE="tree"; python search.py
# or set RETRIEVAL_MODE=tree in your .env
```
The header prints `Retrieval mode: tree`. Citations show the canonical reference + sunnah.com URL.

### 4.5 Phase D — evaluate & report

```bash
python -m eval.run --method tree --no-llm    # lexical baseline, no Ollama
python -m eval.run --method tree             # LLM traversal (needs Ollama)
python -m eval.run --method vector           # needs Ollama + ingested chroma_db
python -m eval.report --write                # head-to-head -> results/REPORT.md
```

**Expected:** per-query `hit@k` lines, a summary block (Hit@1, Hit@3, MRR, book_accuracy,
latency), and a Markdown table.

### 4.6 One-shot smoke test (offline, no Ollama)

```bash
python -m seed.run --source data && python -m seed.build_tree && python -m eval.run --method tree --no-llm && python -m eval.report
```

### 4.7 Confirm nothing broke (regression)

```bash
python -c "import config; from retriever.factory import get_retriever, HybridRetriever; from retriever.tree import TreeRetriever; from eval import metrics; from seed import clean, slugs; print('imports OK, default mode =', config.settings.retrieval_mode)"
```
Should print `imports OK, default mode = vector`.

---

## 5. How to remove a building block (if ever needed)

- **Drop tree retrieval:** set `RETRIEVAL_MODE=vector` (or leave default) and delete
  `retriever/tree/` + `retriever/factory.py`. Revert the one import line in `search.py`.
- **Drop evaluation:** delete `eval/` and `results/`.
- **Drop clean seeding:** delete `seed/` and `data/`; the vector pipeline reads `data.py`.

Because the models are additive and the retriever interface is shared, none of these removals
touch the legacy vector path.

---

## 6. File map (new & changed)

```
NEW
├── ROADMAP.md                    plan & retrieval strategy
├── IMPLEMENTATION.md             this file
├── seed/                         clean-seeding pipeline (Phase A + B)
│   ├── clean.py  slugs.py  fetch.py  validate.py  run.py  build_tree.py
├── retriever/
│   ├── factory.py                mode switch + HybridRetriever
│   └── tree/                     PageIndex vectorless retrieval (Phase C)
│       ├── corpus.py  search.py
├── eval/                         accuracy harness (Phase D)
│   ├── goldset.jsonl  metrics.py  run.py  report.py
└── data/  results/               generated artifacts (gitignored)

CHANGED (non-breaking)
├── config.py         + RETRIEVAL_MODE, paths, tree knobs, UTF-8 console fix
├── hadith/models.py  + Hadith, TreeNode (additive)
├── hadith/__init__.py+ exports
├── hadith/llm.py     lazy ollama import
├── search.py         retriever via factory, richer citations
├── agents/judge.py   canonical reference passthrough
├── .gitignore  .example.env  README.md
```
