# HadithRAG — Roadmap & Retrieval Strategy

> **Status (December 2026):** this is the original plan. The full corpus, tree search, fair
> baselines and evaluation described here are now built: see `README.md` for the current state.
>
> **Focus:** Sahih al-Bukhari only. Clean, structured seeding · proper reference/slug chain ·
> **PageIndex (reasoning-based, vectorless) retrieval** · measurable accuracy evaluation.

This document is the plan for the next phase of the project. It is written to be committed and
reviewed *before* code changes. Nothing here is built yet.

---

## 0. TL;DR — the decision

**We are moving from "pure vector embeddings" to a PageIndex-style, reasoning-based retrieval
architecture — because hadith data is exactly the kind of structured, numbered, hierarchical
corpus where vector similarity underperforms and tree-reasoning wins.**

We keep vector search as an *optional* fallback/hybrid lane, and — critically — we add a
**quantitative evaluation harness** (accuracy %) so every change is proven, not assumed.

---

## 1. Why re-think embeddings for this data

Your instinct ("these are very detailed numbered data, can I try PageIndex?") is right. Here is
the reasoning, made explicit.

### 1.1 What's wrong with embeddings *for this specific corpus*

| Problem | Why it hurts hadith data |
| --- | --- |
| **Similarity ≠ relevance** | Vector search returns *what sounds alike*, not *what answers the question*. "What breaks the fast?" and "the virtues of fasting" embed almost identically but belong to different chapters. |
| **Short texts, weak signal** | Many hadiths are 2–4 lines. Bare bodies embed poorly; near-duplicates (many narrations of the same event) crowd the top-k. |
| **Structure is discarded** | Bukhari's meaning lives in its hierarchy: *Book of Prayer → Chapter on times of prayer → hadith*. Embedding the bare body throws that away. |
| **No traceability** | You can't explain *why* a hadith was retrieved — bad for a religious tool where provenance matters. |

### 1.2 Why hadith data is a *textbook* PageIndex use-case

PageIndex (VectifyAI) builds a **tree of nodes** (title + summary + range) and lets an **LLM
reason down the tree** to the relevant section — "relevance over similarity." It was designed for
*long, structured documents* (financial filings, legal, manuals) and reportedly hit **98.7% on
FinanceBench** vs. much lower for vector RAG.

**Sahih al-Bukhari already IS that tree:**

```
Sahih al-Bukhari                     ← root
├── Book 1: Revelation (بدء الوحي)   ← Kitab node (title + we generate summary)
│   ├── Chapter 1: How revelation began   ← Bab node
│   │   ├── Hadith 1 (Narrated Umar…)      ← leaf
│   │   └── Hadith 2 …
│   └── Chapter 2 …
├── Book 2: Belief (الإيمان)
│   └── …
└── … (97 books)
```

**The huge advantage over generic PageIndex:** you do **not** need an LLM to *parse* the tree out
of a PDF. sunnah.com's API gives you the hierarchy as clean metadata. You get a *perfect,
hand-curated tree for free* — the hardest part of PageIndex is already done.

### 1.3 Verdict

- **Primary retrieval → PageIndex-style tree reasoning.** Best fit for numbered, hierarchical data.
- **Secondary/fallback → vector search** (keep it; useful for paraphrase queries & as a hybrid signal).
- **Prove it with numbers → evaluation harness** (Section 5). We don't *guess* which is better; we measure.

---

## 2. Target data model — the "proper slug chain"

The slug chain is what makes navigation, filtering, citation, and tree-reasoning all work. Mirror
sunnah.com's canonical scheme.

### 2.1 Reference / slug scheme

```
collection   : bukhari
slug         : bukhari/1/1            (collection / book / hadith-in-book)
node_id       : b01                    (book node)  ·  b01-c01 (chapter)  ·  b01-c01-h0001 (leaf)
reference    : "Sahih al-Bukhari 1"   (canonical citation)
in_book_ref  : "Book 1, Hadith 1"
url          : https://sunnah.com/bukhari:1
```

### 2.2 Leaf record (one hadith)

| Field | Example | Role |
| --- | --- | --- |
| `id` | `bukhari-1-1` | stable unique key |
| `slug` | `bukhari/1/1` | URL-safe reference chain |
| `node_id` | `b01-c01-h0001` | position in the tree |
| `collection` | `bukhari` | future multi-collection |
| `book_number` | `1` | Kitab number |
| `book_name_en` | `Revelation` | Kitab title |
| `book_name_ar` | `بدء الوحي` | Arabic Kitab title |
| `chapter_number` | `1` | Bab number |
| `chapter_title_en` | `How Divine Revelation started` | **semantic gold for reasoning** |
| `hadith_number` | `1` | number within collection |
| `reference` | `Sahih al-Bukhari 1` | citation |
| `in_book_reference` | `Book 1, Hadith 1` | scholarly citation |
| `grade` | `Sahih` | authenticity (constant here, but recorded explicitly) |
| `narrator` | `Umar ibn al-Khattab` | parsed from "Narrated X:" |
| `text_en` | *(clean text)* | English matn |
| `url` | `https://sunnah.com/bukhari:1` | source link |

> **Note on Arabic / embeddings:** per your decision, we are **not** doing embeddings in this
> phase and **not** required to store Arabic yet. The schema keeps `*_ar` fields as *optional* so
> we can add them later without a migration.

### 2.3 Node record (book / chapter — the PageIndex tree)

```json
{
  "node_id": "b01",
  "type": "book",
  "title": "Revelation",
  "title_ar": "بدء الوحي",
  "book_number": 1,
  "summary": "How the divine revelation to the Prophet ﷺ began; the first verses; early experiences of wahy.",
  "hadith_range": [1, 7],
  "children": ["b01-c01", "b01-c02"]
}
```

The `summary` is the one thing the source doesn't give us. Two options (decided in Phase B):
generate once with the local LLM, **or** derive a cheap summary from the chapter titles it
contains (no LLM needed). We'll start with the cheap version and upgrade only if eval says so.

### 2.4 Storage format

Move **off `data.py`** (an 82 KB Python literal is not a datastore).

```
data/
├── bukhari.hadiths.jsonl     # one leaf per line — diffable, streamable
├── bukhari.tree.json         # the book/chapter node tree (the PageIndex index)
└── bukhari.books.json        # table-of-contents manifest (page-index style)
```

---

## 3. Clean seeding pipeline

Goal: **collect → clean → structure → validate → persist**, deterministic and re-runnable.

```
sunnah.com API ──▶ normalize ──▶ clean HTML ──▶ parse narrator/chapter
     │                                                    │
     └── paginate all books ──────────────────────────────┘
                                                          ▼
                                       build slug + node_id + references
                                                          ▼
                                              VALIDATE (Section 3.3)
                                                          ▼
              data/bukhari.hadiths.jsonl  +  bukhari.tree.json  +  bukhari.books.json
```

### 3.1 Cleaning rules (fixes the current raw-HTML problem)

- Strip all `<p>`, `<b>`, tags → plain text
- Decode HTML entities & unicode escapes (`ﷺ` → ﷺ, `&quot;` → ")
- Collapse `\n`, tabs, and repeated spaces to single spaces / clean paragraphs
- Trim leading/trailing whitespace
- Split "Narrated X:" prefix into a `narrator` field, keep the body clean

### 3.2 Files to create / change

| File | Action | Purpose |
| --- | --- | --- |
| `seed/fetch.py` | new (replaces `fetch_data.py`) | paginated API pull → raw cache |
| `seed/clean.py` | new | HTML strip, entity decode, narrator parse |
| `seed/build_tree.py` | new | assemble `tree.json` + `books.json` from metadata |
| `seed/validate.py` | new | schema & integrity checks (Section 3.3) |
| `seed/run.py` | new | orchestrates fetch → clean → build → validate |
| `data.py` | **delete** | replaced by JSONL |
| `hadith/models.py` | extend | new `Hadith` + `TreeNode` dataclasses |

### 3.3 Validation gate (fail the seed if any break)

- No empty `text_en`; every leaf has non-empty `narrator` **or** flagged
- `id` / `slug` unique; every leaf's `node_id` resolves to a real tree node
- `hadith_range` on each book node covers its leaves with no gaps/overlaps
- `grade == "Sahih"` for all (we're Bukhari-only)
- Count report: books, chapters, hadiths — printed at end

---

## 4. PageIndex-style retrieval design

### 4.1 The retrieval loop (vectorless)

```
User query
   │
   ▼
Reasoning Agent  ── reformulate + extract intent (already exists, keep)
   │
   ▼
TREE SEARCH (new) ── LLM walks bukhari.tree.json:
   │                  "Given these book summaries, which 1–3 books are relevant?"
   │                  → then within chosen book(s): "which chapters?"
   │                  → returns candidate hadith_ranges  (traceable!)
   ▼
LEAF FETCH ── pull the hadiths in those ranges from JSONL
   │
   ▼
Judge Agent  ── rank/verify the candidates answer the question, compose cited answer
   │            (already exists, upgrade to consume tree-selected candidates)
   ▼
Answer + citations (reference + slug + sunnah.com URL)
```

Every step is **explainable**: "I looked in *Book of Fasting → Chapter: what breaks the fast*."
That traceability is a real feature for a religious tool.

### 4.2 Why this beats embeddings here

- Retrieves by **logical location**, not surface wording
- No embedding model, no vector DB to maintain, no re-embed on every data change
- The tree is small (97 books, ~3.5k chapters) → cheap to reason over
- Near-duplicate narrations no longer crowd results (we pick a *chapter*, then its hadiths)

### 4.3 Files

| File | Action | Purpose |
| --- | --- | --- |
| `retriever/tree/index.py` | new | load & serve `tree.json` |
| `retriever/tree/search.py` | new | LLM tree-traversal retrieval |
| `retriever/vector/*` | keep | fallback / hybrid lane, now optional |
| `agents/judge.py` | upgrade | cite `reference` + `slug` + URL |
| `search.py` | upgrade | route through tree search by default |

---

## 5. Evaluation & accuracy report  ⭐ (the part that makes this credible)

Inspired by **OpenDataBox/MemoryData** — a benchmark suite that unifies memory/RAG evaluation
with a single launcher, method presets, and metrics (**exact-match accuracy, ROUGE-L,
LLM-judge**). We adopt the same *philosophy*: one harness, consistent metrics, comparable runs.

### 5.1 Build a gold eval set

`eval/goldset.jsonl` — 30–50 curated Q→hadith pairs to start:

```json
{"q": "What is the reward of deeds based on?", "gold_ids": ["bukhari-1-1"], "gold_book": 1}
{"q": "What are the five pillars of Islam?",   "gold_ids": ["bukhari-2-8"], "gold_book": 2}
```

### 5.2 Metrics (the "accuracy percentage report")

| Metric | What it measures |
| --- | --- |
| **Hit@k / Recall@k** | Is the gold hadith in the top-k retrieved? (retrieval quality) |
| **Book-routing accuracy** | Did tree search pick the correct Kitab? (PageIndex-specific) |
| **MRR** | How high did the right hadith rank? |
| **Exact-match / F1** *(MemoryData-style)* | Answer contains the gold fact |
| **LLM-judge score** *(MemoryData-style)* | 0–1 faithfulness & relevance of final answer |
| **Latency & LLM-call count** | Cost per query |

### 5.3 The head-to-head report

Run the **same goldset** through both lanes and print a comparison table:

```
eval/run.py --method tree     → results/tree_results.json
eval/run.py --method vector   → results/vector_results.json
eval/report.py                → prints/writes accuracy table (Markdown + JSON)
```

The table will have one row per method, with columns Hit@3, BookAcc, MRR, LLM-judge and
average LLM calls. **Real measured results are in `results/test/REPORT.md`.**

This turns "I think PageIndex is better" into **proof**, and is exactly the kind of artifact that
makes an open-source repo stand out.

### 5.4 Files

| File | Purpose |
| --- | --- |
| `eval/goldset.jsonl` | curated Q→hadith gold pairs |
| `eval/run.py` | run a method over the goldset, dump per-query records |
| `eval/metrics.py` | Hit@k, MRR, book-acc, EM/F1, LLM-judge |
| `eval/report.py` | aggregate → Markdown/JSON accuracy report |
| `results/` | gitignored run outputs (MemoryData-style layout) |

---

## 6. Phased plan (execution order)

| Phase | Deliverable | Depends on | Effort |
| --- | --- | --- | --- |
| **A — Clean seed** | JSONL pipeline, cleaned text, slug chain, validation | — | 1 session |
| **B — Tree index** | `tree.json` + `books.json` from metadata (+ cheap summaries) | A | 1 session |
| **C — Tree retrieval** | vectorless LLM tree-search retriever wired into `search.py` | B | 1–2 sessions |
| **D — Eval harness** | goldset + metrics + head-to-head report (tree vs vector) | A, C | 1–2 sessions |
| **E — Hybrid & tune** | optional vector fallback, re-rank, threshold tuning driven by eval | D | ongoing |
| **F — Product/OSS** | FastAPI + `/hadith/{slug}` route, README refresh, CI, tests | C | later |

**Recommended "today's update":** **Phase A** (clean seed + slug chain). It is the foundation for
everything else, fixes the current raw-HTML defect immediately, and unblocks both retrieval lanes.

---

## 7. Open decisions (resolve before/while building)

1. **Data scope for first pass** — full Bukhari (~7.5k) vs. one complete book to validate the tree first? *(recommend: one full book end-to-end, then scale.)*
2. **Node summaries** — cheap (from chapter titles) vs. LLM-generated? *(recommend: cheap first, upgrade only if eval demands.)*
3. **Keep vector lane?** — yes as fallback/hybrid, or drop entirely for pure PageIndex? *(recommend: keep for the head-to-head eval, decide by the numbers.)*
4. **Arabic text** — add `*_ar` now (display only) or defer? *(schema supports either.)*

---

## 8. References

- PageIndex (VectifyAI) — vectorless, reasoning-based, tree RAG: <https://github.com/VectifyAI/PageIndex>
- PageIndex intro & "relevance over similarity": <https://pageindex.ai/blog/pageindex-intro>
- MemoryData benchmark suite (eval philosophy & metrics): <https://github.com/OpenDataBox/MemoryData>
- sunnah.com (data source & canonical reference scheme): <https://sunnah.com>
