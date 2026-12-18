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
    # Ollama Models
    embedding_model: str = field(
        default_factory=lambda: os.getenv("EMBEDDING_MODEL", "nomic-embed-text:latest")
    )
    llm_model: str = field(
        default_factory=lambda: os.getenv("LLM_MODEL", "llama3.2:1b")
    )
    small_llm_model: str = field(
        default_factory=lambda: os.getenv("SMALL_LLM_MODEL", "llama3.2:1b")
    )

    # Processor threads for the models. Low on purpose: the laptop stays usable.
    llm_threads: int = field(default_factory=lambda: int(os.getenv("LLM_THREADS", "4")))

    # AI-written answers are off: the 1B model misquotes hadiths. Use 8B or larger.
    generate_answers: bool = field(
        default_factory=lambda: os.getenv("GENERATE_ANSWERS", "false").lower() == "true"
    )

    # Search
    n_results: int = field(default_factory=lambda: int(os.getenv("N_RESULTS", "3")))

    # Below this similarity no result was correct in our tests: report "no good match".
    min_similarity: float = field(
        default_factory=lambda: float(os.getenv("MIN_SIMILARITY", "0.67"))
    )

    # keyword | vector | tree | hybrid  (see retriever/factory.py)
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
    # LLM replies saved so evaluations can be re-run quickly.
    llm_cache_path: str = field(
        default_factory=lambda: os.getenv("LLM_CACHE_PATH", "./data/llm_cache")
    )


settings = Settings()
