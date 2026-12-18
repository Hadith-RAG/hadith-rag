"""
seed.validate — integrity gate for the seeded corpus.

Returns (ok, errors, stats). run.py fails the seed if ok is False.
"""

from hadith.models import Hadith


def validate(hadiths: list[Hadith]) -> tuple[bool, list[str], dict]:
    errors: list[str] = []

    seen_ids: set[str] = set()
    seen_slugs: set[str] = set()
    books: set = set()
    chapters: set = set()

    for h in hadiths:
        if not h.text_en or not h.text_en.strip():
            errors.append(f"{h.id}: empty text_en")
        if h.id in seen_ids:
            errors.append(f"duplicate id: {h.id}")
        seen_ids.add(h.id)
        if h.slug in seen_slugs:
            errors.append(f"duplicate slug: {h.slug}")
        seen_slugs.add(h.slug)
        if h.grade != "Sahih":
            errors.append(f"{h.id}: grade is '{h.grade}', expected 'Sahih' (Bukhari-only)")
        if h.book_number is not None:
            books.add(h.book_number)
        if h.book_number is not None and h.chapter_number is not None:
            chapters.add((h.book_number, h.chapter_number))

    with_narrator = sum(1 for h in hadiths if h.narrator)
    stats = {
        "hadiths": len(hadiths),
        "books": len(books),
        "chapters": len(chapters),
        "with_narrator": with_narrator,
        "without_narrator": len(hadiths) - with_narrator,
        "errors": len(errors),
    }

    return (len(errors) == 0, errors, stats)
