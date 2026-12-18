"""
Tree retrieval: an LLM reads Bukhari's table of contents and decides WHERE to look
(the idea behind PageIndex). Ranking inside the chosen books is the same vector
ranking as the plain vector method, so comparing the two isolates one thing:
does navigating the structure help?

The table of contents lists each book with its first chapter titles as a short
summary. It is the fixed start of every prompt, so Ollama reads it once and
reuses it for later questions. Only one short LLM call is needed per question.

If the LLM gives no usable book, the whole corpus is searched and the trace says so.
"""

import numpy as np

from config import settings
from hadith.llm import chat_json
from hadith.models import HadithResult
from retriever.corpus import Corpus

SUMMARY_CHAPTERS = 3
SUMMARY_CHARS = 45

SYSTEM_PROMPT = """\
You are a librarian for the hadith collection Sahih al-Bukhari. \
You know which of its books covers which topic.

BOOKS:
{books}"""

QUESTION_PROMPT = """\
Question: {query}
First name the topic in a few words. Then list the {n} books whose subject is closest \
to that topic, best first."""


class TreeRetriever:
    def __init__(self, corpus: Corpus, ranker):
        self.corpus = corpus
        self.ranker = ranker
        self.by_title = {b.title: b for b in corpus.books}
        self.positions = {
            b.book_number: np.array(
                [corpus.position[hid] for cid in b.children for hid in corpus.chapters[cid].hadith_ids]
            )
            for b in corpus.books
        }
        self.system = SYSTEM_PROMPT.format(books="\n".join(self._entry(b) for b in corpus.books))
        n = min(settings.tree_max_books, len(corpus.books))
        # The model can only answer with real book titles.
        self.schema = {
            "type": "object",
            "properties": {
                "topic": {"type": "string", "maxLength": 80},
                "books": {"type": "array", "items": {"enum": list(self.by_title)}, "minItems": n, "maxItems": n},
            },
            "required": ["topic", "books"],
        }
        self.last_trace: dict = {}

    def _entry(self, book) -> str:
        chapters = [self.corpus.chapters[c].title[:SUMMARY_CHARS] for c in book.children[:SUMMARY_CHAPTERS]]
        return f"- {book.title}: {'; '.join(chapters)}"

    def retrieve(self, query: str, top_k: int) -> list[HadithResult]:
        prompt = QUESTION_PROMPT.format(query=query, n=self.schema["properties"]["books"]["maxItems"])
        messages = [{"role": "system", "content": self.system}, {"role": "user", "content": prompt}]
        reply, seconds = chat_json(messages, self.schema)

        books = [self.by_title[t] for t in dict.fromkeys(reply.get("books", [])) if t in self.by_title]
        pool = np.concatenate([self.positions[b.book_number] for b in books]) if books else None
        results = self.ranker.retrieve(query, top_k, only=pool)
        self.last_trace = {
            "topic": reply.get("topic", ""),
            "books": [{"number": b.book_number, "title": b.title} for b in books],
            "candidates": len(pool) if books else len(self.corpus.hadiths),
            "fallback": not books,
            "llm_seconds": seconds,
        }
        return results
