"""
retriever.tree.search — reasoning-based tree traversal (PageIndex style).

Flow (vectorless):
    query
      -> LLM picks relevant BOOK node(s) from their titles+summaries
      -> LLM picks relevant CHAPTER node(s) within those books
      -> fetch the hadiths in the selected chapters' ranges (candidates)
      -> lightweight lexical scoring to order candidates -> top_k

Returns list[HadithResult] — the SAME type the vector retriever returns, so
agents/judge.py consumes it unchanged (drop-in building block).

If the LLM is unavailable or returns nothing usable, a keyword fallback keeps
retrieval working, so the system degrades gracefully.
"""

import re

from config import settings
from hadith.llm import chat_json
from hadith.models import HadithRecord, HadithResult, Hadith, TreeNode
from retriever.tree.corpus import Corpus

_WORD_RE = re.compile(r"[a-z']+")

BOOK_SELECT_PROMPT = """\
You are the navigation step of a reasoning-based retrieval system for Sahih al-Bukhari.
Given a user question and a numbered list of BOOKS (each with a short summary),
choose the books MOST LIKELY to logically contain the answer.

Respond with valid JSON only:
{"book_ids": ["b01", "b08"]}

Pick relevance, not surface word-overlap. Choose at most %(max)d books. If nothing
fits, return {"book_ids": []}.
"""

CHAPTER_SELECT_PROMPT = """\
You are the navigation step of a reasoning-based retrieval system for Sahih al-Bukhari.
Given a user question and a numbered list of CHAPTERS from the shortlisted books,
choose the chapters MOST LIKELY to contain the answer.

Respond with valid JSON only:
{"chapter_ids": ["b08-c01", "b08-c03"]}

Choose at most %(max)d chapters. If nothing fits, return {"chapter_ids": []}.
"""


class TreeRetriever:
    """Vectorless retriever that reasons over the book/chapter tree."""

    def __init__(self, corpus: Corpus = None, use_llm: bool = True):
        self.corpus = corpus or Corpus()
        self.use_llm = use_llm
        # Expose the last traversal for eval/traceability.
        self.last_trace: dict = {}

    # ── public API (mirrors VectorRetriever.retrieve) ───────────────────────
    def retrieve(self, query: str, top_k: int = None) -> list[HadithResult]:
        top_k = top_k or settings.n_results

        books = self._select_books(query)
        chapters = self._select_chapters(query, books)
        candidates = self._collect_candidates(chapters, books)

        scored = self._score(query, candidates)
        results = [
            HadithResult(record=self._to_record(h), score=s)
            for h, s in scored[:top_k]
        ]

        self.last_trace = {
            "books": [b.node_id for b in books],
            "chapters": [c.node_id for c in chapters],
            "candidates": len(candidates),
            "returned": [r.record.id for r in results],
        }
        return results

    # ── step 1: pick books ──────────────────────────────────────────────────
    def _select_books(self, query: str) -> list[TreeNode]:
        all_books = self.corpus.books
        if len(all_books) <= 1:
            return all_books  # single-book corpus — nothing to choose

        if self.use_llm:
            listing = "\n".join(
                f"{b.node_id}: {b.title} — {b.summary}" for b in all_books
            )
            out = chat_json(
                system_prompt=BOOK_SELECT_PROMPT % {"max": settings.tree_max_books},
                user_message=f"Question: {query}\n\nBOOKS:\n{listing}",
                model=settings.small_llm_model,
            )
            ids = out.get("book_ids") or []
            picked = [b for b in all_books if b.node_id in ids]
            if picked:
                return picked[: settings.tree_max_books]

        # fallback: lexical overlap on titles+summaries
        return self._lexical_top(query, all_books, settings.tree_max_books) or all_books

    # ── step 2: pick chapters within the chosen books ───────────────────────
    def _select_chapters(self, query: str, books: list[TreeNode]) -> list[TreeNode]:
        chapters: list[TreeNode] = []
        for b in books:
            chapters.extend(self.corpus.chapter_nodes_for_book(b))
        if not chapters:
            return []
        if len(chapters) == 1:
            return chapters

        if self.use_llm:
            listing = "\n".join(
                f"{c.node_id}: {c.title}" for c in chapters
            )
            out = chat_json(
                system_prompt=CHAPTER_SELECT_PROMPT % {"max": settings.tree_max_chapters},
                user_message=f"Question: {query}\n\nCHAPTERS:\n{listing}",
                model=settings.small_llm_model,
            )
            ids = out.get("chapter_ids") or []
            picked = [c for c in chapters if c.node_id in ids]
            if picked:
                return picked[: settings.tree_max_chapters]

        return self._lexical_top(query, chapters, settings.tree_max_chapters) or chapters

    # ── step 3: gather candidate hadiths ────────────────────────────────────
    def _collect_candidates(
        self, chapters: list[TreeNode], books: list[TreeNode]
    ) -> list[Hadith]:
        seen: set[str] = set()
        out: list[Hadith] = []
        ranges = [c.hadith_range for c in chapters] or [b.hadith_range for b in books]
        for rng in ranges:
            for h in self.corpus.hadiths_in_range(rng):
                if h.id not in seen:
                    seen.add(h.id)
                    out.append(h)
        return out

    # ── scoring & helpers ───────────────────────────────────────────────────
    def _score(self, query: str, candidates: list[Hadith]) -> list[tuple[Hadith, float]]:
        q = set(_WORD_RE.findall(query.lower()))
        scored = []
        for h in candidates:
            doc = set(_WORD_RE.findall(h.embedding_document().lower()))
            overlap = len(q & doc)
            score = overlap / (len(q) or 1)
            scored.append((h, min(1.0, score)))
        scored.sort(key=lambda t: t[1], reverse=True)
        return scored

    def _lexical_top(self, query: str, nodes: list[TreeNode], k: int) -> list[TreeNode]:
        q = set(_WORD_RE.findall(query.lower()))
        ranked = []
        for n in nodes:
            text = f"{n.title} {n.summary}".lower()
            overlap = len(q & set(_WORD_RE.findall(text)))
            if overlap:
                ranked.append((n, overlap))
        ranked.sort(key=lambda t: t[1], reverse=True)
        return [n for n, _ in ranked[:k]]

    def _to_record(self, h: Hadith) -> HadithRecord:
        # Bridge the rich Hadith into the legacy HadithRecord the judge expects,
        # but keep the clean text + canonical reference.
        rec = HadithRecord(
            id=h.id, text=h.text_en, book=h.collection, number=str(h.hadith_number)
        )
        # Attach extras for richer citations without breaking the dataclass shape.
        rec.reference = h.reference  # type: ignore[attr-defined]
        rec.slug = h.slug  # type: ignore[attr-defined]
        rec.url = h.url  # type: ignore[attr-defined]
        rec.narrator = h.narrator  # type: ignore[attr-defined]
        return rec
