"""
seed.slugs — build the proper slug / reference / node-id chain.

Single source of truth for how a hadith is addressed across the whole system:
retrieval, citations, URLs, and the PageIndex tree all use these helpers so the
scheme never drifts.
"""

COLLECTION = "bukhari"
COLLECTION_NAME = "Sahih al-Bukhari"
BASE_URL = "https://sunnah.com"


def hadith_id(book_number: int | None, in_book_number: int | None, hadith_number: int) -> str:
    """Stable unique key. Prefers book/in-book, falls back to global number."""
    if book_number is not None and in_book_number is not None:
        return f"{COLLECTION}-{book_number}-{in_book_number}"
    return f"{COLLECTION}-{hadith_number}"


def hadith_slug(book_number: int | None, in_book_number: int | None, hadith_number: int) -> str:
    """URL-safe reference chain: collection/book/hadith-in-book."""
    if book_number is not None and in_book_number is not None:
        return f"{COLLECTION}/{book_number}/{in_book_number}"
    return f"{COLLECTION}/{hadith_number}"


def book_node_id(book_number: int) -> str:
    return f"b{book_number:02d}"


def chapter_node_id(book_number: int, chapter_number: int) -> str:
    return f"b{book_number:02d}-c{chapter_number:02d}"


def hadith_node_id(book_number: int | None, chapter_number: int | None, hadith_number: int) -> str:
    """Leaf position in the tree, e.g. b01-c01-h0001."""
    b = f"b{book_number:02d}" if book_number is not None else "b00"
    c = f"-c{chapter_number:02d}" if chapter_number is not None else ""
    return f"{b}{c}-h{hadith_number:04d}"


def canonical_reference(hadith_number: int) -> str:
    """e.g. 'Sahih al-Bukhari 1'."""
    return f"{COLLECTION_NAME} {hadith_number}"


def in_book_reference(book_number: int | None, in_book_number: int | None) -> str | None:
    if book_number is None or in_book_number is None:
        return None
    return f"Book {book_number}, Hadith {in_book_number}"


def hadith_url(hadith_number: int) -> str:
    """sunnah.com canonical URL, e.g. https://sunnah.com/bukhari:1."""
    return f"{BASE_URL}/{COLLECTION}:{hadith_number}"
