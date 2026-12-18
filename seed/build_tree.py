"""
seed.build_tree — assemble the PageIndex-style tree from seeded hadiths.

Reads data/bukhari.hadiths.jsonl and writes:
  - data/bukhari.tree.json    the book -> chapter node tree (with cheap summaries)
  - data/bukhari.books.json   a flat table-of-contents manifest (page-index style)

"Cheap summaries" (per the roadmap): derived from the chapter titles a book
contains — no LLM required. Upgrade to LLM summaries later only if eval demands.

If the corpus lacks book metadata (e.g. seeded from legacy data.py), we emit a
single synthetic book node so the tree is always valid and traversable.

Usage:
    python -m seed.build_tree
"""

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import config  # noqa: F401 — UTF-8 console fix
from hadith.models import Hadith, TreeNode
from seed import slugs

DATA_DIR = PROJECT_ROOT / "data"
HADITHS_PATH = DATA_DIR / "bukhari.hadiths.jsonl"
TREE_PATH = DATA_DIR / "bukhari.tree.json"
BOOKS_PATH = DATA_DIR / "bukhari.books.json"


def load_hadiths() -> list[Hadith]:
    with open(HADITHS_PATH, encoding="utf-8") as f:
        return [Hadith.from_dict(json.loads(line)) for line in f if line.strip()]


def _range(nums: list[int]) -> list[int]:
    return [min(nums), max(nums)]


def _chapter_summary(title: str | None) -> str:
    return title.strip() if title else ""


def _book_summary(book_name: str, chapter_titles: list[str]) -> str:
    """Cheap, LLM-free summary: book name + a sample of its chapter titles."""
    titles = [t for t in chapter_titles if t]
    if not titles:
        return f"{book_name}."
    sample = "; ".join(titles[:8])
    more = "" if len(titles) <= 8 else f"; and {len(titles) - 8} more topics"
    return f"{book_name}. Covers: {sample}{more}."


def build(hadiths: list[Hadith]) -> tuple[list[dict], list[dict]]:
    """Return (tree_nodes_as_dicts, books_manifest)."""
    has_books = any(h.book_number is not None for h in hadiths)

    # Group hadiths -> book -> chapter.
    # book_key/chapter_key fall back to synthetic values when metadata is absent.
    books: dict = {}
    for h in hadiths:
        bkey = h.book_number if h.book_number is not None else 0
        bname = h.book_name_en or (slugs.COLLECTION_NAME if not has_books else f"Book {bkey}")
        ckey = h.chapter_number if h.chapter_number is not None else 0
        ctitle = h.chapter_title_en or ""

        book = books.setdefault(
            bkey, {"name": bname, "name_ar": h.book_name_ar, "chapters": {}}
        )
        chap = book["chapters"].setdefault(ckey, {"title": ctitle, "numbers": [], "ids": []})
        chap["numbers"].append(h.hadith_number)
        chap["ids"].append(h.id)

    tree: list[dict] = []
    manifest: list[dict] = []

    for bkey in sorted(books):
        book = books[bkey]
        chapter_titles = [c["title"] for c in book["chapters"].values()]
        all_nums = [n for c in book["chapters"].values() for n in c["numbers"]]

        book_node = TreeNode(
            node_id=slugs.book_node_id(bkey),
            type="book",
            title=book["name"],
            title_ar=book.get("name_ar"),
            book_number=bkey,
            summary=_book_summary(book["name"], chapter_titles),
            hadith_range=_range(all_nums),
            children=[],
        )

        for ckey in sorted(book["chapters"]):
            chap = book["chapters"][ckey]
            chap_node = TreeNode(
                node_id=slugs.chapter_node_id(bkey, ckey),
                type="chapter",
                title=chap["title"] or f"{book['name']} (no chapter divisions)",
                book_number=bkey,
                chapter_number=ckey,
                summary=_chapter_summary(chap["title"]),
                hadith_range=_range(chap["numbers"]),
                hadith_ids=chap["ids"],
                children=[],
            )
            book_node.children.append(chap_node.node_id)
            tree.append(chap_node.to_dict())

        tree.append(book_node.to_dict())
        manifest.append(
            {
                "node_id": book_node.node_id,
                "book_number": bkey,
                "title": book["name"],
                "title_ar": book.get("name_ar"),
                "chapters": len(book["chapters"]),
                "hadith_range": book_node.hadith_range,
                "hadith_count": len(all_nums),
            }
        )

    # Put book nodes first for readability.
    tree.sort(key=lambda n: (n["type"] != "book", n["node_id"]))
    return tree, manifest


def main():
    hadiths = load_hadiths()
    tree, manifest = build(hadiths)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(TREE_PATH, "w", encoding="utf-8") as f:
        json.dump(tree, f, ensure_ascii=False, indent=2)
    with open(BOOKS_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    n_books = sum(1 for n in tree if n["type"] == "book")
    n_chaps = sum(1 for n in tree if n["type"] == "chapter")
    print(f"Tree built: {n_books} book node(s), {n_chaps} chapter node(s)")
    print(f"  -> {TREE_PATH.relative_to(PROJECT_ROOT)}")
    print(f"  -> {BOOKS_PATH.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
