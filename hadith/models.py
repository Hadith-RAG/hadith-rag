"""Typed data models for HadithRAG."""

from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class HadithRecord:
    """A single hadith record."""

    id: str  # e.g. "bukhari_1"
    text: str  # English body text
    book: str  # e.g. "Sahih al-Bukhari"
    number: str  # hadith number


@dataclass
class HadithResult:
    """A retrieval result wrapping a HadithRecord with its score."""

    record: HadithRecord
    score: float  # cosine similarity (0.0–1.0)


# ─────────────────────────────────────────────────────────────────────────────
# Phase A/B — richer, structured models for the clean-seed + PageIndex tree.
# These are ADDITIVE. The legacy HadithRecord/HadithResult above are untouched,
# so the existing vector pipeline keeps working. New building blocks live here.
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class Hadith:
    """
    A fully-structured hadith with the proper slug/reference chain.

    This is the leaf record persisted to data/bukhari.hadiths.jsonl.
    Arabic and grade fields are optional so nothing forces a migration later.
    """

    id: str  # "bukhari-1-1"
    slug: str  # "bukhari/1/1"  (collection/book/hadith-in-book)
    node_id: str  # "b01-c01-h0001"  position in the tree
    collection: str  # "bukhari"
    collection_name: str  # "Sahih al-Bukhari"
    hadith_number: int  # number within the collection
    reference: str  # "Sahih al-Bukhari 1"
    text_en: str  # clean English matn (no HTML)
    grade: str = "Sahih"  # Bukhari is Sahih throughout

    book_number: Optional[int] = None
    book_name_en: Optional[str] = None
    book_name_ar: Optional[str] = None
    chapter_number: Optional[int] = None
    chapter_title_en: Optional[str] = None
    in_book_number: Optional[int] = None  # hadith index within its book
    in_book_reference: Optional[str] = None  # "Book 1, Hadith 1"
    narrator: Optional[str] = None  # parsed from "Narrated X:"
    text_ar: Optional[str] = None  # Arabic matn (optional)
    url: Optional[str] = None  # sunnah.com link

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Hadith":
        # Only pass keys the dataclass knows about — forward-compatible.
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in d.items() if k in known})

    def embedding_document(self) -> str:
        """
        Contextual document used for indexing/retrieval: prepend the structural
        location so 'where it lives' is part of the signal. Works for both the
        vector lane and as leaf text shown to the tree/judge LLM.
        """
        parts = [f"Collection: {self.collection_name}"]
        if self.book_name_en:
            parts.append(f"Book: {self.book_name_en}")
        if self.chapter_title_en:
            parts.append(f"Chapter: {self.chapter_title_en}")
        if self.narrator:
            parts.append(f"Narrated by {self.narrator}:")
        parts.append(self.text_en)
        return "\n".join(parts)


@dataclass
class TreeNode:
    """
    A node in the PageIndex-style hierarchy (book or chapter).

    Persisted to data/bukhari.tree.json. Leaf hadiths are referenced by
    hadith_range, not embedded, to keep the tree small and reasoning-cheap.
    """

    node_id: str  # "b01" or "b01-c01"
    type: str  # "book" | "chapter"
    title: str
    summary: str = ""
    title_ar: Optional[str] = None
    book_number: Optional[int] = None
    chapter_number: Optional[int] = None
    hadith_range: Optional[list] = None  # [first_number, last_number]
    children: list = field(default_factory=list)  # child node_ids

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "TreeNode":
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in d.items() if k in known})
