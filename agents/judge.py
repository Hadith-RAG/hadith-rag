"""
Stage 3 - Judge and answer.

The LLM never gets to answer from memory:
  1. `judge`  picks which retrieved hadiths actually address the question.
     If none do, the user gets a fixed "not found" message and nothing is generated.
  2. `answer` writes from those hadiths only, citing them as [1], [2]...
     The program, not the model, turns [1] into "Sahih al-Bukhari 1423", and
     removes any number that was not supplied, so a reference can't be invented.
"""

import re

from config import settings
from hadith.llm import chat_json, chat_stream
from hadith.models import HadithResult

NOT_FOUND = (
    "I could not find a hadith in Sahih al-Bukhari that answers this question, "
    "so I will not guess."
)
MAX_HADITH_CHARS = 1200  # a few narrations run to several pages

JUDGE_PROMPT = """\
You check whether hadiths answer a question. A hadith is relevant only if its text \
itself addresses what is asked. Sharing a general theme with the question is not enough. \
If no hadith addresses the question, return an empty list. Reply with JSON only."""

ANSWER_PROMPT = """\
Now answer the question in 2 to 4 sentences, using ONLY these hadiths: {allowed}.
After each statement cite its hadith number in square brackets, like [{example}].
Do not add rulings, opinions or facts that are not in the text."""

DIRECT_SYSTEM_PROMPT = """\
You are the assistant of a hadith search tool. Reply briefly and politely.
Never quote or cite a hadith. If the message is not about Islam or hadith, say that
you can only help people search Sahih al-Bukhari."""


def _conversation(query: str, results: list[HadithResult]) -> list[dict]:
    hadiths = "\n\n".join(
        f"[{i}] {r.record.text[:MAX_HADITH_CHARS]}" for i, r in enumerate(results, 1)
    )
    return [
        {"role": "system", "content": JUDGE_PROMPT},
        {"role": "user", "content": f"{hadiths}\n\nQuestion: {query}\nWhich hadith numbers answer it?"},
    ]


def judge(query: str, results: list[HadithResult]) -> tuple[list[int], float]:
    """Returns (1-based positions of the relevant hadiths, seconds)."""
    if not results:
        return [], 0.0
    number = {"type": "integer", "minimum": 1, "maximum": len(results)}
    schema = {
        "type": "object",
        "properties": {"relevant": {"type": "array", "items": number, "maxItems": len(results)}},
        "required": ["relevant"],
    }
    reply, seconds = chat_json(_conversation(query, results), schema, model=settings.llm_model)
    picked = {n for n in reply.get("relevant", []) if isinstance(n, int) and 1 <= n <= len(results)}
    return sorted(picked), seconds


def answer(query: str, results: list[HadithResult], relevant: list[int], on_token) -> tuple[str, bool]:
    """Stream the answer. Returns (text, came from cache)."""
    if not relevant:
        on_token(NOT_FOUND)
        return NOT_FOUND, False
    allowed = ", ".join(f"[{n}]" for n in relevant)
    messages = _conversation(query, results) + [
        {"role": "assistant", "content": f'{{"relevant": {relevant}}}'},
        {"role": "user", "content": ANSWER_PROMPT.format(allowed=allowed, example=relevant[0])},
    ]
    return chat_stream(messages, on_token)


def resolve_citations(text: str, results: list[HadithResult], relevant: list[int]) -> str:
    """Replace [n] with the real reference; drop numbers that were not allowed."""

    def reference(match: re.Match) -> str:
        numbers = [int(n) for n in re.findall(r"\d+", match.group(0))]
        refs = [results[n - 1].record.reference for n in numbers if n in relevant]
        return f"[{'; '.join(refs)}]" if refs else ""

    return re.sub(r"\[\d+(?:\s*,\s*\d+)*\]", reference, text)


def direct_answer(query: str, on_token) -> str:
    """Reply to greetings and off-topic messages, without hadiths."""
    messages = [
        {"role": "system", "content": DIRECT_SYSTEM_PROMPT},
        {"role": "user", "content": query},
    ]
    return chat_stream(messages, on_token)[0]
