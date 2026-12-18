"""
seed — clean-seeding pipeline for HadithRAG (Phase A).

Building block: this package produces data/bukhari.hadiths.jsonl (clean, structured,
with a proper slug/reference chain) from either the local sunnah.com API or the
legacy data.py. It is fully self-contained — delete this folder and the existing
vector pipeline still runs off data.py.

Run:
    python -m seed.run                 # auto source (API if up, else data.py)
    python -m seed.run --source data   # force legacy data.py
    python -m seed.run --source api    # force sunnah.com API
"""
