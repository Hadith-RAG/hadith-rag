"""
seed.lk — load the complete Sahih al-Bukhari from the LK Hadith Corpus.

Structure (book -> chapter -> hadith) comes from the Leeds / King Saud University
(LK) Hadith Corpus, whose Bukhari folder was manually checked by its authors:
    Altammami, Atwell & Alsalka (2019), "The Arabic-English Parallel Corpus of
    Authentic Hadith", IJASAT.   https://github.com/ShathaTm/LK-Hadith-Corpus

The LK English text lost many spaces at line breaks ("upon theintentions").
We restore SPACES ONLY - no letter is ever added, removed or changed:
  1. if a second copy of the same translation (fawazahmed0/hadith-api) has the
     same letters, copy its word boundaries;
  2. otherwise split an unknown word when both halves are common known words.

Its hadith numbers also drift from the standard (sunnah.com / Fath al-Bari)
numbering by a few positions in many books, which would make citations wrong.
`align_numbers` re-assigns the standard number by matching each text against the
reference copy, and marks the few it cannot confirm (`number_verified=False`).

Downloads are cached in data/raw/ (git-ignored).
"""

import csv
import io
import json
import re
import tarfile
from collections import Counter, defaultdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"
LK_URL = "https://codeload.github.com/ShathaTm/LK-Hadith-Corpus/tar.gz/refs/heads/master"
SPACING_URL = "https://raw.githubusercontent.com/fawazahmed0/hadith-api/1/editions/eng-bukhari.json"

_WORD_RE = re.compile(r"[A-Za-z]+")
_MIN_HALF_COUNT = 5  # both halves of a split must be at least this common


def _is_letter(ch: str) -> bool:
    return ch.isascii() and ch.isalnum()


def letters(text: str) -> str:
    """Lower-cased ASCII letters/digits only: the part spacing repair must preserve."""
    return "".join(c for c in text if _is_letter(c)).lower()


def _download() -> None:
    import requests

    lk_dir = RAW_DIR / "lk" / "Bukhari"
    if not (lk_dir / "Chapter97.csv").exists():
        print("  downloading LK Hadith Corpus...")
        resp = requests.get(LK_URL, timeout=120)
        resp.raise_for_status()
        lk_dir.mkdir(parents=True, exist_ok=True)
        with tarfile.open(fileobj=io.BytesIO(resp.content)) as tar:
            for m in tar.getmembers():
                # Write by basename only, so archive paths can't escape lk_dir.
                name = Path(m.name).name
                if "/Bukhari/" in m.name and re.fullmatch(r"Chapter\d+\.csv", name):
                    (lk_dir / name).write_bytes(tar.extractfile(m).read())

    spacing = RAW_DIR / "eng-bukhari.json"
    if not spacing.exists():
        print("  downloading reference copy for spacing...")
        resp = requests.get(SPACING_URL, timeout=120)
        resp.raise_for_status()
        spacing.write_bytes(resp.content)


def copy_spacing(text: str, reference: str) -> str:
    """Insert into `text` the word gaps `reference` has. Letters must be identical."""
    gaps, i, pending = set(), 0, False
    for ch in reference:
        if _is_letter(ch):
            if pending:
                gaps.add(i)
            i, pending = i + 1, False
        elif ch.isspace():
            pending = True

    out, i, spaced = [], 0, True
    for ch in text:
        if _is_letter(ch):
            if i in gaps and not spaced:
                out.append(" ")
            i, spaced = i + 1, False
        elif ch.isspace():
            spaced = True
        out.append(ch)
    return "".join(out)


def split_glued(text: str, vocab: Counter) -> str:
    """Split words missing from `vocab` into two common words, when possible."""

    def fix(m: re.Match) -> str:
        w = m.group(0)
        low = w.lower()
        if len(w) < 4 or low in vocab:
            return w
        best, best_score = None, 0
        for i in range(1, len(w)):
            a, b = vocab[low[:i]], vocab[low[i:]]
            if min(a, b) >= _MIN_HALF_COUNT and a * b > best_score:
                # One-letter halves are only real words when they are "a", "i", "o".
                if (i == 1 and low[0] not in "aio") or (i == len(w) - 1 and low[-1] not in "ai"):
                    continue
                best, best_score = i, a * b
        return f"{w[:best]} {w[best:]}" if best else w

    return _WORD_RE.sub(fix, text)


def parse_label(label: str, book: int) -> int:
    """First number of an LK label: '408-409' -> 408. Fixes the Book 26 numbering."""
    n = int(float(label.split("-")[0]))
    # LK labels 'Umrah 7811-7842; those hadiths are 1773-1804 in the standard.
    return n - 6038 if book == 26 and n > 7563 else n


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z]{3,}", text.lower()))


def align_numbers(raw: list[dict], reference: list[dict], window: int = 40) -> Counter:
    """
    Replace each LK number with the standard number of the same text.

    Only reference hadiths within `window` of the LK label are considered, so a
    repeated narration elsewhere in the book can't be picked by mistake. Equal
    matches go to the candidate closest to the drift of the previous hadith.
    """
    by_number = defaultdict(list)
    for h in reference:
        if h["text"]:
            by_number[int(h["hadithnumber"])].append((letters(h["text"]), _words(h["text"])))

    stats, drift = Counter(), 0
    for r in raw:
        label, key, words = r["hadith_number"], letters(r["body_en"]), _words(r["body_en"])
        best = (0.0, 0, label + drift)
        for n in range(label - window, label + window + 1):
            for ref_key, ref_words in by_number.get(n, ()):
                union = len(words | ref_words) or 1
                sim = 1.0 if key == ref_key else 0.99 * len(words & ref_words) / union
                best = max(best, (round(sim, 2), -abs(n - label - drift), n))
        sim, _, number = best
        r["number_verified"] = sim >= 0.6
        if r["number_verified"]:
            drift = number - label
        else:
            number = label + drift
        stats["numbers confirmed by text" if r["number_verified"] else "numbers NOT confirmed"] += 1
        stats["numbers corrected"] += number != label
        r["hadith_number"] = number
    return stats


def load() -> list[dict]:
    """Return the raw hadith dicts expected by seed.run."""
    _download()
    csv.field_size_limit(10**8)

    with open(RAW_DIR / "eng-bukhari.json", encoding="utf-8") as f:
        reference_hadiths = json.load(f)["hadiths"]
    ref_texts = [h["text"] for h in reference_hadiths]
    by_letters = {letters(t): t for t in ref_texts if t}
    vocab = Counter(w.lower() for t in ref_texts for w in _WORD_RE.findall(t))

    raw, stats = [], Counter()
    for book in range(1, 98):
        path = RAW_DIR / "lk" / "Bukhari" / f"Chapter{book}.csv"
        with open(path, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        for r in rows:
            text = r["English_Hadith"]
            reference = by_letters.get(letters(text))
            if reference:
                fixed = copy_spacing(text, reference)
                stats["spacing copied from reference"] += 1
            else:
                fixed = split_glued(text, vocab)
                stats["spacing repaired by vocabulary"] += 1
            if letters(fixed) != letters(text):
                raise ValueError(f"spacing repair changed letters in {r['Hadith_number']}")

            has_chapter = r["Section_Number"] != "nan"
            chapter_title = None
            if has_chapter:
                chapter_title = split_glued(r["Section_English"], vocab).strip()
            raw.append(
                {
                    "hadith_number": parse_label(r["Hadith_number"], book),
                    "book_number": book,
                    "book_name_en": r["Chapter_English"].strip(),
                    "book_name_ar": r["Chapter_Arabic"].strip(),
                    "chapter_number": int(float(r["Section_Number"])) if has_chapter else None,
                    "chapter_title_en": chapter_title,
                    "in_book_number": None,
                    "body_en": fixed,
                    "body_ar": r["Arabic_Hadith"],
                }
            )
    stats += align_numbers(raw, reference_hadiths)
    for k, v in stats.items():
        print(f"  {k}: {v}")
    return raw
