# HadithRAG — Agentic Hadith Search System

A search and question-answering system over **Sahih al-Bukhari** hadiths, powered by a
**3-stage agentic LLM pipeline**. Ask a question in plain English — intelligent agents decide
whether to retrieve hadiths, validate relevance, and compose a scholarly answer with citations.

It supports **two retrieval strategies** behind a single switch:

- **`vector`** — classic ChromaDB semantic search (the original default).
- **`tree`** — **PageIndex-style, vectorless, reasoning-based** retrieval that walks Bukhari's
  Book → Chapter hierarchy. Better fit for this highly-structured, numbered corpus.
- **`hybrid`** — tree first, vector fallback.

A built-in **evaluation harness** (Hit@k, MRR, book-routing accuracy) lets you *prove* which
strategy is better instead of guessing. See **`ROADMAP.md`** (strategy) and
**`IMPLEMENTATION.md`** (what/why/how-to-run).

**Stack:** Python · ChromaDB · Ollama · nomic-embed-text · llama3.2:3b · llama3.1:8b

---

## Architecture — Agentic Flow

```
USER INPUT
    │
    ▼
┌─────────────────────────────────────┐
│  Stage 1: REASONING AGENT          │
│  Model: llama3.2:3b                │
│  Job: Understand query, extract    │
│       intent, reformulate for      │
│       better retrieval             │
└──────────────┬──────────────────────┘
               │
               ▼
┌─────────────────────────────────────┐
│  Stage 2: ROUTING AGENT            │
│  Model: llama3.2:3b                │
│  Job: Decide — does this query     │
│       need hadith retrieval or     │
│       a direct answer?             │
└──────────┬──────────┬───────────────┘
           │          │
     ┌─────┘          └─────┐
     ▼                      ▼
 [RETRIEVE]           [DIRECT ANSWER]
     │                      │
     ▼                      ▼
┌──────────────┐   ┌──────────────────┐
│ ChromaDB     │   │ LLM answers      │
│ Vector Search│   │ without hadiths  │
│ (top 3)      │   │ (greetings, etc) │
└──────┬───────┘   └──────────────────┘
       │
       ▼
┌─────────────────────────────────────┐
│  Stage 3: JUDGE AGENT              │
│  Model: llama3.1:8b                │
│  Job: Validate retrieved hadiths   │
│       are relevant. If yes →       │
│       compose answer with          │
│       citations. If no → "I don't  │
│       have knowledge on this."     │
└─────────────────────────────────────┘
       │
       ▼
    RESPONSE
```

---

## Project Structure

```
hadith-rag/
│
├── search.py              # CLI entry point — runs the full agentic pipeline
├── config.py              # Centralized settings (env vars, RETRIEVAL_MODE, UTF-8 fix)
├── data.py                # 100 hadiths from Sahih al-Bukhari (legacy vector source)
├── requirements.txt       # Python dependencies
├── .env                   # Environment configuration
│
├── hadith/                # Shared kernel package
│   ├── __init__.py        # Re-exports core types
│   ├── models.py          # HadithRecord/HadithResult + Hadith/TreeNode (new)
│   └── llm.py             # Ollama chat wrappers (lazy import)
│
├── seed/                  # Clean-seeding pipeline (opt-in building block)
│   ├── clean.py           # HTML strip, entity decode, narrator parse
│   ├── slugs.py           # slug / reference / node-id chain (single source of truth)
│   ├── fetch.py           # data.py (offline) + sunnah.com API source adapters
│   ├── validate.py        # integrity gate
│   ├── run.py             # → data/bukhari.hadiths.jsonl
│   └── build_tree.py      # → data/bukhari.tree.json + books.json
│
├── retriever/             # Retrieval package
│   ├── factory.py         # get_retriever() by RETRIEVAL_MODE + HybridRetriever
│   ├── vector/            # ChromaDB vector retriever (legacy default)
│   │   ├── retriever.py    # VectorRetriever — semantic similarity search
│   │   └── ingest.py       # Embed hadiths → store in ChromaDB
│   └── tree/              # PageIndex-style vectorless retrieval (opt-in)
│       ├── corpus.py       # loads JSONL + tree
│       └── search.py       # TreeRetriever — reasons book → chapter → hadiths
│
├── agents/                # Agentic LLM pipeline
│   ├── reasoning.py       # Stage 1 — query understanding (llama3.2:3b)
│   ├── router.py          # Stage 2 — retrieve or direct (llama3.2:3b)
│   └── judge.py           # Stage 3 — validate & answer (llama3.1:8b)
│
├── eval/                  # Accuracy harness (opt-in building block)
│   ├── goldset.jsonl       # curated Q → gold hadith pairs
│   ├── metrics.py          # Hit@k, MRR, book-routing accuracy
│   ├── run.py              # evaluate a method → results/
│   └── report.py           # head-to-head table → results/REPORT.md
│
├── data/                  # Generated corpus + tree (gitignored)
├── results/               # Generated eval outputs (gitignored)
├── chroma_db/             # Auto-generated vector database (gitignored)
├── ROADMAP.md             # Strategy: PageIndex + evaluation plan
├── IMPLEMENTATION.md      # What was built, why, and how to run/test it
├── COMMIT_GUIDE.md        # Step-by-step git commit guide
├── Requirements.md        # Full dependency documentation
└── README.md              # This file
```

---

## Prerequisites

| Requirement | Version | Notes                            |
| ----------- | ------- | -------------------------------- |
| Python      | 3.10+   | Tested on Python 3.10            |
| Ollama      | Latest  | Local LLM runtime                |
| Docker      | Latest  | For sunnah.com API (data source) |

### Ollama Models

```bash
ollama pull nomic-embed-text    # Embeddings (274 MB)
ollama pull llama3.2:3b         # Reasoning + Routing agents (2.0 GB)
ollama pull llama3.1:8b         # Judge + Final answer (4.9 GB)
```

---

## Setup

### 1. Clone & Navigate

```bash
git clone <your-repo-url>
cd hadith-rag
```

### 2. Virtual Environment

```bash
python -m venv venv

# Windows (PowerShell)
.\venv\Scripts\activate

# macOS / Linux
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment

Copy `.example.env` to `.env` and adjust if needed:

```env
CHROMA_DB_PATH=./chroma_db
EMBEDDING_MODEL=nomic-embed-text:latest
LLM_MODEL=llama3.1:8b
SMALL_LLM_MODEL=llama3.2:3b
N_RESULTS=3

# Retrieval strategy: vector (default) | tree (PageIndex) | hybrid
RETRIEVAL_MODE=vector
```

### 5. Prepare the data for your chosen mode

**Vector mode (default)** — ingest embeddings into ChromaDB:

```bash
python -m retriever.vector.ingest
```

```
Ingesting 100 hadiths into ChromaDB...
  ...
SUCCESS: 100 hadiths stored in ChromaDB
```

**Tree / hybrid mode (PageIndex)** — seed the clean corpus and build the tree (no embeddings needed):

```bash
python -m seed.run --source data     # → data/bukhari.hadiths.jsonl
python -m seed.build_tree            # → data/bukhari.tree.json + books.json
```

> Use `--source api` instead of `--source data` (with the sunnah.com API running) to seed the
> full Book/Chapter structure. See the **Building Blocks** section below for details.

### 6. Run Agentic Search

```bash
python search.py
```

---

## Usage Examples

### Hadith Query (Retrieves)

```
Enter your question: What did the Prophet say about prayer?

[Stage 1] Reasoning
  → Intent: hadith_search
  → Reformulated: hadiths about prayer salah importance and rulings

[Stage 2] Routing
  → Action: retrieve

[Stage 3] Retrieval
  → Found 3 hadiths (top score: 0.782)

[Stage 4] Judge & Answer
--- LLM Answer ---
Based on the retrieved hadiths, the Prophet (ﷺ) emphasized...

--- Referenced Hadiths ---
[1] bukhari | Hadith #8 (score: 0.782)
    ...
```

### Greeting (Direct Answer)

```
Enter your question: Hello!

[Stage 1] Reasoning → Intent: greeting
[Stage 2] Routing → Action: direct_answer
[Stage 3] Direct Answer

Assalamu alaikum! I'm here to help with Islamic hadith questions...
```

### Off-Topic (Direct Answer)

```
Enter your question: What is quantum physics?

[Stage 1] Reasoning → Intent: off_topic
[Stage 2] Routing → Action: direct_answer
[Stage 3] Direct Answer

I'm specialized in Islamic hadith knowledge...
```

---

## Model Strategy

| Agent                    | Model              | Size   | Purpose              |
| ------------------------ | ------------------ | ------ | -------------------- |
| Reasoning (Stage 1)      | `llama3.2:3b`      | 2.0 GB | Fast query analysis  |
| Routing (Stage 2)        | `llama3.2:3b`      | 2.0 GB | Fast classification  |
| Judge + Answer (Stage 3) | `llama3.1:8b`      | 4.9 GB | Quality final answer |
| Embeddings               | `nomic-embed-text` | 274 MB | Vector embeddings    |

---

## Notes

- `chroma_db/` is auto-generated — delete it and re-run ingest to rebuild
- Ollama must be **running** before executing any script
- The agentic pipeline makes 2–3 LLM calls per query (faster on GPU)
- `data.py` contains 100 hadiths for testing — increase `HADITH_COUNT` in `.env` for more

---

## Building Blocks — Clean Seeding, PageIndex Tree & Evaluation

These are **modular, opt-in** additions (see `ROADMAP.md`). They sit alongside the
existing vector pipeline — the default behavior is unchanged, and you can delete any
of the `seed/`, `retriever/tree/`, or `eval/` folders and the original system still runs.

### 1. Clean seed pipeline (Phase A)

Turns raw, HTML-laden hadith text into a clean, structured corpus with a proper
**slug / reference chain** (`slug`, `node_id`, `reference`, `narrator`, `url`, `grade`).

```bash
python -m seed.run                 # auto: sunnah.com API if reachable, else data.py
python -m seed.run --source data   # force legacy data.py (fully offline)
python -m seed.run --source api    # force the local sunnah.com API
```

Output → `data/bukhari.hadiths.jsonl` (one clean JSON hadith per line).

### 2. PageIndex tree (Phase B)

Builds the book → chapter tree (with cheap, LLM-free summaries) that reasoning-based
retrieval walks.

```bash
python -m seed.build_tree
```

Output → `data/bukhari.tree.json` + `data/bukhari.books.json` (table of contents).

### 3. Retrieval modes (Phase C + hybrid)

Switch the retriever with one env var — no code changes:

```env
RETRIEVAL_MODE=vector   # legacy ChromaDB semantic search (default)
RETRIEVAL_MODE=tree     # PageIndex-style vectorless reasoning over the tree
RETRIEVAL_MODE=hybrid   # tree first, vector fallback to fill top-k
```

All three expose the same interface, so `search.py` and the judge agent are unchanged.

### 4. Accuracy evaluation (Phase D)

Measure retrieval quality with a gold set (inspired by
[OpenDataBox/MemoryData](https://github.com/OpenDataBox/MemoryData)):

```bash
python -m eval.run --method vector      # run a method over eval/goldset.jsonl
python -m eval.run --method tree        # (add --no-llm for the lexical fallback)
python -m eval.report --write           # head-to-head table -> results/REPORT.md
```

Metrics: **Hit@1, Hit@3, MRR, book-routing accuracy, latency**.

---

## License

This project is for educational and research purposes.
