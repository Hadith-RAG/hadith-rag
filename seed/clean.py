"""
seed.clean — text normalization for hadith bodies.

Fixes the #1 current defect: raw HTML/escaped text in the `text` field.
Pure functions, standard library only. Easy to unit-test and remove.
"""

import html
import re

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"[ \t ]+")
_MULTI_NL_RE = re.compile(r"\n{3,}")
# Matches a leading "Narrated X:" (optionally "Narrated by X:") attribution line.
_NARRATOR_RE = re.compile(
    r"^\s*Narrated\s+(?:by\s+)?(?P<name>[^:.\n]{1,120}?)\s*[:.]", re.IGNORECASE
)


def clean_text(raw: str) -> str:
    """Strip HTML, decode entities, and normalize whitespace to clean prose."""
    if not raw:
        return ""

    text = raw
    # Turn block/line tags into newlines so paragraphs survive tag removal.
    text = re.sub(r"(?i)</?(p|br|div|li)\s*/?>", "\n", text)
    # Remove any remaining tags.
    text = _TAG_RE.sub("", text)
    # Decode HTML entities (&quot;, &amp;, numeric refs, etc.).
    text = html.unescape(text)
    # Normalize whitespace: collapse spaces, cap consecutive newlines.
    text = _WS_RE.sub(" ", text)
    text = _MULTI_NL_RE.sub("\n\n", text)
    # Trim each line, then join, then trim the whole thing.
    text = "\n".join(line.strip() for line in text.splitlines())
    text = _MULTI_NL_RE.sub("\n\n", text).strip()
    return text


def extract_narrator(text: str) -> tuple[str | None, str]:
    """
    Split a leading 'Narrated X:' attribution from the body.

    Returns (narrator_or_None, body_without_attribution). If no attribution is
    found, returns (None, original_text).
    """
    if not text:
        return None, text

    m = _NARRATOR_RE.match(text)
    if not m:
        return None, text

    narrator = m.group("name").strip()
    # Drop trailing role words that aren't part of the name.
    narrator = re.sub(r"\s+", " ", narrator)
    body = text[m.end():].strip()
    # If stripping the attribution left nothing, keep the original text.
    if not body:
        return narrator, text
    return narrator, body


def clean_hadith_body(raw: str) -> tuple[str | None, str]:
    """Convenience: clean then extract narrator. Returns (narrator, clean_body)."""
    cleaned = clean_text(raw)
    return extract_narrator(cleaned)
