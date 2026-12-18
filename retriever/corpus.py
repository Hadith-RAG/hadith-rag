"""
retriever.tree.corpus — in-memory access to the seeded corpus + tree.

Loads data/bukhari.hadiths.jsonl and data/bukhari.tree.json once and provides
lookups the tree search and eval both need. No external services.
"""

import json
from pathlib import Path

from config import settings
from hadith.models import Hadith, TreeNode


class Corpus:
    def __init__(self, hadiths_path: str = None, tree_path: str = None):
        self.hadiths_path = Path(hadiths_path or settings.hadiths_path)
        self.tree_path = Path(tree_path or settings.tree_path)

        self.hadiths: list[Hadith] = self._load_hadiths()
        self.by_number: dict[int, Hadith] = {h.hadith_number: h for h in self.hadiths}
        self.by_id: dict[str, Hadith] = {h.id: h for h in self.hadiths}

        self.nodes: list[TreeNode] = self._load_tree()
        self.books: list[TreeNode] = [n for n in self.nodes if n.type == "book"]
        self.chapters: dict[str, TreeNode] = {
            n.node_id: n for n in self.nodes if n.type == "chapter"
        }

    def _load_hadiths(self) -> list[Hadith]:
        if not self.hadiths_path.exists():
            raise FileNotFoundError(
                f"{self.hadiths_path} not found. Run: python -m seed.run"
            )
        with open(self.hadiths_path, encoding="utf-8") as f:
            return [Hadith.from_dict(json.loads(line)) for line in f if line.strip()]

    def _load_tree(self) -> list[TreeNode]:
        if not self.tree_path.exists():
            raise FileNotFoundError(
                f"{self.tree_path} not found. Run: python -m seed.build_tree"
            )
        with open(self.tree_path, encoding="utf-8") as f:
            return [TreeNode.from_dict(d) for d in json.load(f)]

    def hadiths_in_range(self, rng: list[int]) -> list[Hadith]:
        if not rng:
            return []
        lo, hi = rng[0], rng[1]
        return [self.by_number[n] for n in range(lo, hi + 1) if n in self.by_number]

    def chapter_nodes_for_book(self, book: TreeNode) -> list[TreeNode]:
        return [self.chapters[cid] for cid in book.children if cid in self.chapters]
