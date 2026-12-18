# Requirements

See `README.md` for setup steps.

| Needed | Why |
| --- | --- |
| Python 3.10+ | tested on 3.13 |
| Ollama | runs the models locally |
| `nomic-embed-text` (274 MB) | embeddings |
| `llama3.2:1b` (1.3 GB) | navigation, judging, answers |

Python packages are in `requirements.txt` (and `requirements-dev.txt` for tests, paper and slides).

## Settings (`.env`)

| Variable | Default | Meaning |
| --- | --- | --- |
| `RETRIEVAL_MODE` | `vector` | method used by `search.py` |
| `N_RESULTS` | `3` | hadiths shown by `search.py` |
| `SMALL_LLM_MODEL` | `llama3.2:1b` | navigation, understanding, routing |
| `LLM_MODEL` | `llama3.2:1b` | judge and answers |
| `GENERATE_ANSWERS` | `false` | let the AI write answers in `search.py`; needs an 8B model or larger |
| `MIN_SIMILARITY` | `0.67` | below this, "no good match" |
| `LLM_THREADS` | `4` | processor threads; raise it for speed, lower it if the laptop slows down |
| `EMBEDDING_MODEL` | `nomic-embed-text:latest` | changing it means re-running ingest |
| `TREE_MAX_BOOKS` | `3` | books the tree method may open |
