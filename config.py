"""
Centralized configuration for HadithRAG.
Single load_dotenv(), all settings in one typed dataclass.
"""

from dataclasses import dataclass, field
from dotenv import load_dotenv
import os
import sys

load_dotenv()

# Windows consoles default to cp1252 and crash on Arabic / ﷺ / arrows.
# Reconfigure stdout/stderr to UTF-8 once, centrally. Harmless on other OSes.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass


@dataclass
class Settings:
    # ChromaDB
    chroma_db_path: str = field(
        default_factory=lambda: os.getenv("CHROMA_DB_PATH", "./chroma_db")
    )

    # Ollama Models
    embedding_model: str = field(
        default_factory=lambda: os.getenv("EMBEDDING_MODEL", "nomic-embed-text:latest")
    )
    llm_model: str = field(
        default_factory=lambda: os.getenv("LLM_MODEL", "llama3.1:8b")
    )
    small_llm_model: str = field(
        default_factory=lambda: os.getenv("SMALL_LLM_MODEL", "llama3.2:3b")
    )

    # Search
    n_results: int = field(default_factory=lambda: int(os.getenv("N_RESULTS", "3")))

    # ── Retrieval mode (building block switch) ──────────────────────────────
    # "vector" (default, legacy)  | "tree" (PageIndex, vectorless)  | "hybrid"
    # Default keeps existing behavior so nothing breaks until you opt in.
    retrieval_mode: str = field(
        default_factory=lambda: os.getenv("RETRIEVAL_MODE", "vector")
    )
    # Data artifacts produced by the seed/build_tree pipeline.
    hadiths_path: str = field(
        default_factory=lambda: os.getenv("HADITHS_PATH", "./data/bukhari.hadiths.jsonl")
    )
    tree_path: str = field(
        default_factory=lambda: os.getenv("TREE_PATH", "./data/bukhari.tree.json")
    )
    # Tree retrieval knobs.
    tree_max_books: int = field(
        default_factory=lambda: int(os.getenv("TREE_MAX_BOOKS", "3"))
    )
    tree_max_chapters: int = field(
        default_factory=lambda: int(os.getenv("TREE_MAX_CHAPTERS", "4"))
    )


settings = Settings()
