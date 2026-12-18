"""
seed.run — orchestrate fetch → clean → build slug chain → validate → write JSONL.

Usage:
    python -m seed.run                 # auto: API if reachable, else data.py
    python -m seed.run --source data   # force legacy data.py (offline)
    python -m seed.run --source api    # force sunnah.com API
    python -m seed.run --source lk     # full Bukhari, 97 books (recommended)
    python -m seed.run --limit 50      # cap number of hadiths (API paging size)

Output:
    data/bukhari.hadiths.jsonl
"""

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import config  # noqa: F401 — applies the central UTF-8 console fix on import
from hadith.models import Hadith
from seed import clean, fetch, lk, slugs, validate as validate_mod

DATA_DIR = PROJECT_ROOT / "data"
OUT_PATH = DATA_DIR / "bukhari.hadiths.jsonl"


def build_hadith(raw: dict) -> Hadith:
    """Map a raw source dict into a fully-structured Hadith with the slug chain."""
    narrator, body = clean.clean_hadith_body(raw.get("body_en", ""))

    num = raw["hadith_number"]
    book_no = raw.get("book_number")
    chap_no = raw.get("chapter_number")
    in_book_no = raw.get("in_book_number")

    return Hadith(
        id=slugs.hadith_id(book_no, in_book_no, num),
        slug=slugs.hadith_slug(book_no, in_book_no, num),
        node_id=slugs.hadith_node_id(book_no, chap_no, num),
        collection=slugs.COLLECTION,
        collection_name=slugs.COLLECTION_NAME,
        hadith_number=num,
        reference=slugs.canonical_reference(num),
        number_verified=raw.get("number_verified", True),
        text_en=body,
        grade="Sahih",
        book_number=book_no,
        book_name_en=raw.get("book_name_en"),
        book_name_ar=raw.get("book_name_ar"),
        chapter_number=chap_no,
        chapter_title_en=raw.get("chapter_title_en"),
        in_book_number=in_book_no,
        in_book_reference=slugs.in_book_reference(book_no, in_book_no),
        narrator=narrator,
        text_ar=clean.clean_text(raw["body_ar"]) if raw.get("body_ar") else None,
        url=slugs.hadith_url(num),
    )


def make_ids_unique(hadiths: list[Hadith]) -> list[Hadith]:
    """A few numbers hold two separate texts; suffix the repeats (bukhari-567-b)."""
    seen: dict[str, int] = {}
    for h in hadiths:
        n = seen[h.id] = seen.get(h.id, 0) + 1
        if n > 1:
            suffix = chr(ord("a") + n - 1)
            h.id, h.slug, h.node_id = f"{h.id}-{suffix}", f"{h.slug}{suffix}", f"{h.node_id}{suffix}"
    return hadiths


def load_raw(source: str, limit: int) -> list[dict]:
    if source == "data":
        print("Source: legacy data.py")
        return fetch.from_data_py()
    if source == "api":
        print("Source: sunnah.com API")
        return fetch.from_api(limit=limit)

    if source == "lk":
        print("Source: LK Hadith Corpus (full Sahih al-Bukhari)")
        return lk.load()

    # auto — try API, fall back to data.py
    try:
        print("Source: auto — trying API...")
        raw = fetch.from_api(limit=limit)
        if raw:
            print(f"  API returned {len(raw)} hadiths")
            return raw
        print("  API returned nothing — falling back to data.py")
    except Exception as e:
        print(f"  API unavailable ({type(e).__name__}) — falling back to data.py")
    return fetch.from_data_py()


def write_jsonl(hadiths: list[Hadith], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for h in hadiths:
            f.write(json.dumps(h.to_dict(), ensure_ascii=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description="Seed clean, structured hadiths.")
    parser.add_argument("--source", choices=["auto", "data", "api", "lk"], default="auto")
    parser.add_argument("--limit", type=int, default=100, help="API page size / cap")
    args = parser.parse_args()

    raw = load_raw(args.source, args.limit)
    print(f"Building {len(raw)} structured hadiths...")
    hadiths = make_ids_unique([build_hadith(r) for r in raw])

    ok, errors, stats = validate_mod.validate(hadiths)
    print("\n--- Validation ---")
    for k, v in stats.items():
        print(f"  {k}: {v}")

    if not ok:
        print("\nVALIDATION FAILED:")
        for e in errors[:20]:
            print(f"  - {e}")
        if len(errors) > 20:
            print(f"  ... and {len(errors) - 20} more")
        sys.exit(1)

    write_jsonl(hadiths, OUT_PATH)
    print(f"\nSUCCESS: wrote {len(hadiths)} hadiths -> {OUT_PATH.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
