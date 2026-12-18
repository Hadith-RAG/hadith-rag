# HadithRAG

Research prototype: **does Sahih al-Bukhari's own Book > Chapter structure help a computer find
the right hadith?** It searches the full collection with five methods, compares them on the same
questions, and replies with the exact hadith text and its reference.

Everything runs locally on a normal laptop (no graphics card, no paid API).

## The data

| | |
| --- | --- |
| Hadiths | 7,345 |
| Books / chapters | 97 / 3,473 |
| Structure and text | [LK Hadith Corpus](https://github.com/ShathaTm/LK-Hadith-Corpus) (Leeds and King Saud universities) |
| Numbering and word spacing | checked against a second copy of the same translation ([hadith-api](https://github.com/fawazahmed0/hadith-api)) |

Two problems in the source were found and repaired (`seed/lk.py`):

- **Missing spaces** ("upon theintentions"). Only spaces are added; the code stops if any letter changes.
- **Shifted numbers.** 2,195 hadith numbers differed from the standard numbering, so citations would
  have pointed to the wrong hadith. 7,266 numbers are now confirmed by matching the text; the other
  79 are marked `number_verified: false`.

## The methods

| Name | How it finds hadiths |
| --- | --- |
| `keyword-text` | BM25 word matching on the hadith text |
| `keyword` | BM25, also using the book title, chapter title and narrator |
| `vector` | similarity of meaning (embeddings), exact search |
| `tree` | an LLM reads the table of contents and picks 3 of 97 books, then the same vector ranking runs inside them |
| `hybrid` | merges the keyword, vector and tree rankings |

The tree method adapts the idea of [PageIndex](https://github.com/VectifyAI/PageIndex) to a
collection that already has an expert-made table of contents.

## How answers are kept safe

1. **The hadith itself is the answer.** The program quotes the exact text with its reference and link.
2. **Weak matches are refused.** If nothing is similar enough, it says "no good match".
3. **AI-written answers are off.** In our check, the 1B model changed the meaning of a hadith. They can
   be turned on with `GENERATE_ANSWERS=true` and a larger `LLM_MODEL`. The program then writes the
   references and removes any citation number the AI invents.

Known gap: questions about modern topics ("buying Bitcoin") still get an unrelated hadith. This tool
does not give religious rulings.

## Run it

You need [Python 3.10+](https://www.python.org) and [Ollama](https://ollama.com).

```bash
ollama pull nomic-embed-text      # embeddings, 274 MB
ollama pull llama3.2:1b           # language model, 1.3 GB

python -m venv .venv
.venv\Scripts\activate            # macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt

python -m seed.run --source lk    # download and clean the corpus
python -m seed.build_tree         # build the table of contents
python -m retriever.vector.ingest # embeddings (about an hour, once)

python app.py                     # demo: http://127.0.0.1:8000
```

Step-by-step help for the demo: `RUN_DEMO.md`. Command line version: `python search.py "What should I say when someone sneezes?"`

## Evaluate

```bash
python -m eval.run --set test     # run every method on the test questions
python -m eval.report --set test  # write results/test/REPORT.md
python -m pytest                  # unit tests (pip install -r requirements-dev.txt)
```

`eval/goldset_dev.jsonl` (10 questions) is for tuning only. `eval/goldset_test.jsonl` (40 questions)
is for the final comparison. The answer key was drafted with AI help and **still needs to be checked
by someone with hadith knowledge**.

## Layout

```
seed/        download, clean, renumber, build the tree
retriever/   keyword, vector, tree and hybrid search
agents/      understand, route, judge and answer
eval/        questions, metrics, report
web/, app.py demo page
paper/       draft paper and slides
tests/       unit tests
```

`data.py`, `fetch_data.py` and `IMPLEMENTATION.md` belong to the first version (100 hadiths).
`ROADMAP.md` is the original plan.
