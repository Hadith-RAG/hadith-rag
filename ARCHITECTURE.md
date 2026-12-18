# Architecture

```
 SET UP ONCE
   LK Hadith Corpus -> repair spaces -> fix numbering -> validate
        |-> bukhari.hadiths.jsonl   7,345 hadiths
        |-> bukhari.tree.json       97 books > 3,473 chapters
        '-> vectors.npy             one embedding per hadith

 EVERY QUESTION
   question
      |-> keyword (BM25) ---------------------------.
      |-> vector  (all hadiths) ---------------------+-> hybrid (rank fusion)
      '-> tree    (LLM picks 3 books -> vector) ----'          |
                                                     similar enough to the question?
                                                        |                 |
                                                       yes                no
                                                        |                 |
                                              exact hadith text,     "no good match"
                                              reference and link
```

## Design decisions

- **Tree and vector share the same ranker.** The only difference is whether the AI first narrows
  the search to three books, so the comparison measures navigation and nothing else.
- **The table of contents is always the start of the prompt.** Ollama keeps the processed text, so
  it is read once and later questions are fast.
- **The AI can only reply with real book titles** (a JSON schema lists them), so it can't invent one.
- **Book entries include a short summary** (their first three chapter titles). In a tuning test with
  a 3B model this raised correct book choices from 4 to 8 out of 10 questions.
- **No vector database.** Comparing 7,345 vectors directly takes milliseconds and is exact.
- **LLM replies are saved** in `data/llm_cache/` with their original duration, so a repeated question
  is instant and reports still show the true cost.
