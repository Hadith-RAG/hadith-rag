"""
seed.fetch — source adapters that yield RAW hadith dicts (pre-clean).

Two sources, same output shape so the rest of the pipeline is source-agnostic:

  raw = {
    "hadith_number": int,
    "book_number": int | None,
    "book_name_en": str | None,
    "book_name_ar": str | None,
    "chapter_number": int | None,
    "chapter_title_en": str | None,
    "in_book_number": int | None,
    "body_en": str,   # raw, possibly HTML
    "body_ar": str | None,
  }

`from_data_py` works fully offline off the existing data.py, so Phase A is
runnable right now without Docker/the API.
"""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

API_URL = "http://localhost:5000/v1/hadiths"
API_HEADERS = {"x-aws-secret": "secret"}


def from_data_py() -> list[dict]:
    """Read the legacy data.py list and map it into the raw shape."""
    from data import hadiths  # legacy source of truth

    raw = []
    for h in hadiths:
        num = int(h["number"])
        raw.append(
            {
                "hadith_number": num,
                "book_number": None,
                "book_name_en": None,
                "book_name_ar": None,
                "chapter_number": None,
                "chapter_title_en": None,
                "in_book_number": None,
                "body_en": h["text"],
                "body_ar": None,
            }
        )
    return raw


def from_api(limit: int = 100, max_pages: int = 100) -> list[dict]:
    """
    Pull Bukhari from the local sunnah.com API with pagination.

    Requires `requests` and the API running (cd api && docker compose up -d).
    Raises a clear error if unavailable so run.py can fall back to data.py.
    """
    import requests  # imported lazily so data.py source needs no extra deps

    raw = []
    page = 1
    while page <= max_pages:
        resp = requests.get(
            API_URL,
            headers=API_HEADERS,
            params={"collection": "bukhari", "limit": limit, "page": page},
            timeout=30,
        )
        resp.raise_for_status()
        batch = resp.json().get("data", [])
        if not batch:
            break

        for h in batch:
            en = next((x for x in h.get("hadith", []) if x.get("lang") == "en"), None)
            ar = next((x for x in h.get("hadith", []) if x.get("lang") == "ar"), None)
            if not en or not en.get("body"):
                continue

            # Chapter/book metadata lives on the english sub-record when present.
            book = en.get("book") or {}
            chapter = en.get("chapter") or {}

            raw.append(
                {
                    "hadith_number": int(h["hadithNumber"]),
                    "book_number": _as_int(book.get("bookNumber")),
                    "book_name_en": book.get("bookName"),
                    "book_name_ar": (ar.get("book") or {}).get("bookName") if ar else None,
                    "chapter_number": _as_int(chapter.get("chapterNumber")),
                    "chapter_title_en": chapter.get("chapterTitle"),
                    "in_book_number": _as_int(en.get("ourHadithNumber")),
                    "body_en": en["body"],
                    "body_ar": ar.get("body") if ar else None,
                }
            )

        if len(batch) < limit:
            break
        page += 1

    return raw


def _as_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None
