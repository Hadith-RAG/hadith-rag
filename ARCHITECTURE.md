# HadithRAG — Architecture

How the system works, end to end. HadithRAG answers plain-English questions about **Sahih
al-Bukhari** by combining a 3-stage agentic LLM pipeline with a **PageIndex-style, reasoning-based
retriever** that walks Bukhari's Book → Chapter hierarchy instead of relying only on vector
similarity.

---

## 1. The big picture

```
                                 ┌──────────────────────────────────────────────┐
                                 │                 USER QUESTION                  │
                                 │        "What breaks the fast in Ramadan?"      │
                                 └───────────────────────┬────────────────────────┘
                                                         │
                     ┌───────────────────────────────────▼───────────────────────────────────┐
                     │                        AGENTIC PIPELINE                                  │
                     │                                                                          │
                     │   ┌────────────────┐    ┌────────────────┐    ┌─────────────────────┐   │
                     │   │  1. REASONING  │───▶│   2. ROUTING   │───▶│   3. JUDGE + ANSWER │   │
                     │   │  understand &  │    │  retrieve or   │    │  validate relevance │   │
                     │   │  reformulate   │    │  direct answer │    │  & compose w/ cites │   │
                     │   │  (llama3.2:3b) │    │  (llama3.2:3b) │    │    (llama3.1:8b)    │   │
                     │   └────────────────┘    └───────┬────────┘    └──────────▲──────────┘   │
                     │                                 │ retrieve               │ hadiths       │
                     └─────────────────────────────────┼────────────────────────┼──────────────┘
                                                       │                        │
                                    ┌──────────────────▼────────────────────────┴──────────────┐
                                    │              RETRIEVAL LAYER  (switchable)                 │
                                    │                RETRIEVAL_MODE = vector | tree | hybrid     │
                                    │                                                            │
                                    │   ┌───────────────────────┐   ┌──────────────────────┐   │
                                    │   │   VECTOR (ChromaDB)    │   │   TREE (PageIndex)   │   │
                                    │   │  embed query, cosine   │   │  LLM reasons down    │   │
                                    │   │  similarity, top-k     │   │  Book → Chapter →    │   │
                                    │   │                        │   │  hadiths (vectorless)│   │
                                    │   └───────────▲────────────┘   └──────────▲───────────┘   │
                                    └───────────────┼───────────────────────────┼───────────────┘
                                                    │                           │
                     ┌──────────────────────────────┴───────────┐   ┌───────────┴────────────────┐
                     │           chroma_db/  (embeddings)         │   │  data/bukhari.hadiths.jsonl │
                     │                                            │   │  data/bukhari.tree.json     │
                     └──────────────────────────────▲─────────────┘   └───────────▲────────────────┘
                                                    │                             │
                                    ┌───────────────┴─────────────────────────────┴───────────────┐
                                    │                    SEED PIPELINE (offline)                    │
                                    │  sunnah.com API / data.py                                     │
                                    │      → clean HTML  → parse narrator  → build slug chain        │
                                    │      → validate    → JSONL + PageIndex tree                    │
                                    └───────────────────────────────────────────────────────────────┘
```

---

## 2. The seed pipeline — clean, structured data

Bad data caps retrieval quality no matter how good the retriever is. The seed pipeline turns raw,
HTML-laden hadith text into a clean, structured corpus with a proper reference chain.

```
RAW (sunnah.com API or data.py)
   "<p>\n Narrated 'Umar bin Al-Khattab:\n I heard Allah's Messenger (ﷺ) ...</p>"
        │
        ▼   seed/clean.py     strip HTML · decode entities · normalize whitespace · split narrator
        │
        ▼   seed/slugs.py     build the slug / reference / node-id chain
        │
        ▼   seed/validate.py  unique ids, non-empty text, grade == Sahih
        ▼
CLEAN  →  data/bukhari.hadiths.jsonl
{
  "id": "bukhari-1",
  "slug": "bukhari/1",
  "node_id": "b01-c01-h0001",
  "collection_name": "Sahih al-Bukhari",
  "reference": "Sahih al-Bukhari 1",
  "narrator": "'Umar bin Al-Khattab",
  "text_en": "I heard Allah's Messenger (ﷺ) saying, \"The reward of deeds depends upon the intentions...\"",
  "grade": "Sahih",
  "book_number": 1, "book_name_en": "Revelation",
  "chapter_number": 1, "chapter_title_en": "How the Divine Revelation started",
  "url": "https://sunnah.com/bukhari:1"
}
```

**The slug chain** (`slug`, `node_id`, `reference`, `url`) is the backbone: it powers filtering,
tree navigation, and scholarly-correct citations, and it never drifts because a single module
(`seed/slugs.py`) defines it.

---

## 3. The PageIndex tree — Bukhari as a navigable structure

`seed/build_tree.py` assembles the corpus into a Book → Chapter tree. Bukhari **already is** this
tree — the hierarchy comes straight from the metadata, so no LLM is needed to build it.

```
Sahih al-Bukhari                                  ← root
├── b01  Book 1: Revelation            range [1..7]     summary: "How revelation began; first verses..."
│   ├── b01-c01  How Divine Revelation started   [1..3]
│   └── b01-c02  ...                              [4..7]
├── b02  Book 2: Belief                range [8..58]    summary: "Pillars; branches of faith; haya..."
│   ├── b02-c01  Islam is built on five           [8..8]
│   └── b02-c02  ...                              [9..58]
└── ...  (97 books)
```

Each node carries a **title**, a short **summary**, and the **hadith range** it covers. The tree
is small (≈97 books, a few thousand chapters), so an LLM can reason over it cheaply.

---

## 4. Retrieval — two strategies, one interface

Both retrievers expose the same `retrieve(query, top_k) → list[HadithResult]`, so the rest of the
system doesn't care which is active. You switch with one environment variable.

### 4.1 Vector retrieval (the original)

```
query ──embed──▶ [ vector ] ──cosine similarity──▶ nearest hadiths (top-k)
```

Fast and simple, but it retrieves what *sounds* alike. Two very different rulings can sit close in
embedding space, and short hadith bodies give a weak signal.

### 4.2 Tree retrieval (PageIndex, vectorless)

```
query
  │
  ▼  ① the LLM reads the BOOK titles + summaries → picks the relevant book(s)
  │        "fasting" → Book of Fasting
  ▼  ② the LLM reads that book's CHAPTER titles → picks the relevant chapter(s)
  │        → Chapter: "What breaks the fast"
  ▼  ③ fetch the hadiths in those chapters' ranges  (candidates)
  ▼  ④ order candidates → return top-k  (with a full trace of the path taken)
```

This retrieves by **logical location**, not surface wording — closer to how a scholar actually
finds a ruling. Every result is **traceable**: you can see it came from *Book of Fasting →
Chapter on what breaks the fast*. If the LLM is unavailable, a keyword fallback keeps it working.

### 4.3 Hybrid

Runs tree retrieval first and tops up with vector results if needed — best of both.

---

## 5. Why PageIndex for this data

Hadith collections are **highly structured and numbered**. For that shape of data, retrieval is
often a *reasoning* problem — "which chapter logically contains this?" — not a *similarity*
problem. PageIndex was built exactly for long, structured documents, and here Bukhari's Book →
Chapter hierarchy is a ready-made index.

| | Vector RAG | PageIndex (tree) |
| --- | --- | --- |
| Matches on | Surface similarity | Logical relevance |
| Uses structure | No (bare chunks) | Yes (Book → Chapter) |
| Explainable | No | Yes — traceable path |
| Needs embeddings / vector DB | Yes | No |
| Short-text weakness | Hurts | Not affected |

We don't just assert this is better — we **measure** it (next section).

---

## 6. Evaluation — proving it, not guessing

The `eval/` harness (inspired by OpenDataBox/MemoryData) runs the **same gold set** of
question → correct-hadith pairs through each retrieval mode and computes accuracy.

```
eval/goldset.jsonl ──▶ eval/run.py --method vector ─┐
                       eval/run.py --method tree   ─┼──▶ results/*.json ──▶ eval/report.py
                                                    ┘                        │
                                                                             ▼
                                            ┌───────────────────────────────────────────────┐
                                            │  method   Hit@1  Hit@3  MRR   BookAcc  Latency │
                                            │  vector   ...    ...    ...     —      ...      │
                                            │  tree     ...    ...    ...    ...     ...      │
                                            └───────────────────────────────────────────────┘
```

**Metrics**
- **Hit@1 / Hit@3** — is the correct hadith in the top-1 / top-3 results? (retrieval quality)
- **MRR** (Mean Reciprocal Rank) — how *high* did the correct hadith rank? (1.0 = always first)
- **Book-routing accuracy** — did tree retrieval pick the correct Book? (PageIndex-specific)
- **Latency** — cost per query.

Run the two modes, compare the table, and let the numbers decide which strategy ships.

---

## 7. Design principles

- **Building blocks, not rewrites.** Every new capability (`seed/`, `retriever/tree/`, `eval/`)
  is opt-in and removable. The original vector pipeline is still the default and untouched.
- **One switch.** `RETRIEVAL_MODE = vector | tree | hybrid` changes strategy with zero code edits.
- **Graceful degradation.** Offline seeding from `data.py`, keyword fallback when the LLM is down,
  a UTF-8 console fix for Arabic text — the system keeps running under imperfect conditions.
- **Traceable & citable.** Every answer carries a canonical reference (`Sahih al-Bukhari N`) and a
  sunnah.com link; tree retrieval also records the exact Book → Chapter path it followed.

---

## 8. Request lifecycle (one query, start to finish)

```
1. User: "What breaks the fast in Ramadan?"
2. Reasoning agent   → intent = hadith_search; reformulated = "rulings on what invalidates fasting"
3. Routing agent     → action = retrieve
4. Retriever (tree)  → Book of Fasting → Chapter "What breaks the fast" → candidate hadiths → top-3
5. Judge agent       → confirms relevance, composes an answer grounded ONLY in those hadiths
6. Response          → answer + citations [Sahih al-Bukhari N] + sunnah.com links
```
```
