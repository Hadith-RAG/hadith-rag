"""
Web demo: compare the search methods side by side on one question.

    python app.py            then open http://127.0.0.1:8000

Standard library only. It listens on this computer only (127.0.0.1).
"""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from config import settings
from eval.run import load_questions
from retriever.corpus import Corpus
from retriever.factory import get_retriever

ROOT = Path(__file__).resolve().parent
PORT = 8000
TOP_K = 3
SHOWN = ["keyword", "vector", "tree", "hybrid"]  # tree and hybrid need the language model


class Engine:
    """Loads everything once. One request at a time: the models share one CPU."""

    def __init__(self):
        self.corpus = Corpus()
        self.retrievers = {m: get_retriever(m, self.corpus) for m in SHOWN}
        self.lock = threading.Lock()
        self.gold = {
            q["q"].lower(): q["gold_numbers"] for s in ("dev", "test") for q in load_questions(s)
        }

    def search(self, query: str, method: str) -> dict:
        with self.lock:
            start = time.time()
            retriever = self.retrievers[method]
            results = retriever.retrieve(query, TOP_K)
            seconds = time.time() - start
            trace = getattr(retriever, "last_trace", None)
        gold = self.gold.get(query.lower())
        return {
            "seconds": round(seconds, 2),
            # LLM steps answered from the saved cache report their original time.
            "saved_from": trace["llm_seconds"] if trace and trace["llm_seconds"] > seconds else None,
            "trace": trace,
            # Only the vector score is comparable between questions.
            "weak": method == "vector" and results[0].score < settings.min_similarity,
            "results": [
                {
                    "reference": r.record.reference,
                    "url": r.record.url,
                    "book": r.record.book_name,
                    "chapter": r.record.chapter_title,
                    "narrator": r.record.narrator,
                    "text": r.record.text,
                    "correct": int(r.record.number) in gold if gold else None,
                }
                for r in results
            ],
        }


class Handler(BaseHTTPRequestHandler):
    engine: Engine

    def do_GET(self):
        url = urlparse(self.path)
        params = {k: v[0] for k, v in parse_qs(url.query).items()}
        query, method = params.get("q", "").strip()[:300], params.get("method", "vector")
        if url.path == "/":
            self._send((ROOT / "web" / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif url.path == "/api/report":
            path = ROOT / "results" / "test" / "REPORT.md"
            report = path.read_text(encoding="utf-8") if path.exists() else ""
            self._json({"report": report, "hadiths": len(self.engine.corpus.hadiths),
                        "books": len(self.engine.corpus.books), "chapters": len({(h.book_number, h.chapter_number) for h in self.engine.corpus.hadiths if h.chapter_number}),
                        "model": settings.small_llm_model,
                        "known": list(self.engine.gold)})
        elif url.path == "/api/search" and query and method in SHOWN:
            try:
                self._json(self.engine.search(query, method))
            except (BrokenPipeError, ConnectionError) as e:
                self._fail(f"{type(e).__name__}: is Ollama running? {e}")
        else:
            self.send_error(404)

    def _json(self, data: dict, status: int = 200) -> None:
        self._send(json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8", status)

    def _send(self, body: bytes, content_type: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _fail(self, message: str) -> None:
        try:
            self._json({"error": message}, 503)
        except OSError:
            pass  # the browser already closed the connection

    def log_message(self, *args):
        pass


def main():
    print("Loading the corpus and indexes...")
    Handler.engine = Engine()
    print(f"Ready: http://127.0.0.1:{PORT}   (Ctrl+C to stop)")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
