"""In-memory access to the seeded corpus + tree, shared by every retriever."""

import json
from pathlib import Path

from config import settings
from hadith.models import Hadith, TreeNode


class Corpus:
    def __init__(self, hadiths_path: str = None, tree_path: str = None):
        self.hadiths = [Hadith.from_dict(d) for d in self._jsonl(hadiths_path or settings.hadiths_path)]
        self.position = {h.id: i for i, h in enumerate(self.hadiths)}

        path = Path(tree_path or settings.tree_path)
        self._require(path, "seed.build_tree")
        nodes = [TreeNode.from_dict(d) for d in json.loads(path.read_text(encoding="utf-8"))]
        self.books = [n for n in nodes if n.type == "book"]
        self.chapters = {n.node_id: n for n in nodes if n.type == "chapter"}

    @staticmethod
    def _require(path: Path, module: str) -> None:
        if not path.exists():
            raise FileNotFoundError(f"{path} not found. Run: python -m {module}")

    def _jsonl(self, path: str) -> list[dict]:
        self._require(Path(path), "seed.run --source lk")
        with open(path, encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    def documents(self, context: bool) -> list[str]:
        """Text to index. `context` adds the book title, chapter title and narrator."""
        return [h.embedding_document() if context else h.text_en for h in self.hadiths]
