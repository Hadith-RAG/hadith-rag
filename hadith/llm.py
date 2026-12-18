"""
Ollama chat wrappers shared by all agents.

Temperature is 0 and the seed fixed, so runs are repeatable. JSON replies are cached
on disk together with how long they originally took: re-running an evaluation is
quick, and still reports the true cost of the LLM calls.
"""

import hashlib
import json
import os
import time
from pathlib import Path

import ollama

from config import settings

# OLLAMA_HOST=0.0.0.0 tells the *server* to listen everywhere; clients can't connect to it.
client = ollama.Client(host=os.getenv("OLLAMA_HOST", "").replace("0.0.0.0", "127.0.0.1") or None)

# 6,144 tokens hold the table of contents (about 4,000) plus a question.
OPTIONS = {"temperature": 0, "seed": 42, "num_ctx": 6144, "num_thread": settings.llm_threads}
KEEP_ALIVE = "15m"  # then the model is unloaded and its memory is freed


def _cache_file(model: str, messages: list, schema: dict) -> Path:
    key = json.dumps([model, messages, schema, OPTIONS], sort_keys=True, ensure_ascii=False)
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]
    return Path(settings.llm_cache_path) / f"{digest}.json"


def chat_json(messages: list[dict], schema: dict, model: str = None) -> tuple[dict, float]:
    """
    Ask for JSON matching `schema`. Returns (reply, seconds the model took).

    The reply is {} if the model's output can't be parsed; callers must handle it.
    """
    model = model or settings.small_llm_model
    path = _cache_file(model, messages, schema)
    if path.exists():
        saved = json.loads(path.read_text(encoding="utf-8"))
        return saved["reply"], saved["seconds"]

    start = time.time()
    response = client.chat(
        model=model,
        messages=messages,
        format=schema,
        options=OPTIONS | {"num_predict": 300},
        keep_alive=KEEP_ALIVE,
    )
    seconds = round(time.time() - start, 2)
    try:
        reply = json.loads(response.message.content)
    except (json.JSONDecodeError, TypeError):
        reply = {}
    if not isinstance(reply, dict):
        reply = {}

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"reply": reply, "seconds": seconds}, ensure_ascii=False), encoding="utf-8")
    return reply, seconds


def chat_stream(messages: list[dict], on_token, model: str = None) -> tuple[str, bool]:
    """
    Stream an answer through `on_token`. Returns (full text, came from cache).

    A saved answer is sent in one piece, so a repeated demo question is instant.
    """
    model = model or settings.llm_model
    path = _cache_file(model, messages, {"stream": True})
    if path.exists():
        text = json.loads(path.read_text(encoding="utf-8"))["reply"]
        on_token(text)
        return text, True

    start, parts = time.time(), []
    for chunk in client.chat(
        model=model,
        messages=messages,
        stream=True,
        options=OPTIONS | {"num_predict": 400},
        keep_alive=KEEP_ALIVE,
    ):
        token = chunk.message.content or ""
        parts.append(token)
        on_token(token)
    text = "".join(parts)
    path.parent.mkdir(parents=True, exist_ok=True)
    saved = {"reply": text, "seconds": round(time.time() - start, 2)}
    path.write_text(json.dumps(saved, ensure_ascii=False), encoding="utf-8")
    return text, False
