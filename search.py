"""
HadithRAG command line.

    python search.py "What should I say when someone sneezes?"

Prints the closest hadiths word for word. With GENERATE_ANSWERS=true (and a model of
8B or larger) it first runs the full pipeline: understand -> route -> judge -> answer.
"""

import sys

from config import settings
from hadith.models import HadithResult
from retriever.factory import get_retriever


def print_hadiths(results: list[HadithResult]) -> None:
    for r in results:
        h = r.record
        narrator = f"Narrated {h.narrator}: " if h.narrator else ""
        print(f"\n{h.reference}  ({h.book_name} > {h.chapter_title or '-'})\n{h.url}\n{narrator}{h.text}")


def generate(query: str, retriever) -> None:
    from agents.judge import answer, direct_answer, judge, resolve_citations
    from agents.reasoning import reason
    from agents.router import route

    routing = route(query, reason(query))
    print(f"Route: {routing['action']}")
    if routing["action"] == "direct_answer":
        print(direct_answer(query, lambda token: None))
        return
    results = retriever.retrieve(query, settings.n_results)
    relevant, _ = judge(query, results)
    print(f"Judge: {len(relevant)} of {len(results)} relevant\n")
    text, _ = answer(query, results, relevant, lambda token: None)
    print(resolve_citations(text, results, relevant))
    print_hadiths([results[n - 1] for n in relevant])


def main():
    query = " ".join(sys.argv[1:]).strip() or input("Enter your question: ").strip()
    if not query:
        return
    retriever = get_retriever()
    print(f"Method: {settings.retrieval_mode}")
    if settings.generate_answers:
        generate(query, retriever)
        return

    results = retriever.retrieve(query, settings.n_results)
    # Only the vector score is comparable between questions.
    weak = settings.retrieval_mode == "vector" and results[0].score < settings.min_similarity
    if not results or weak:
        print("No good match in Sahih al-Bukhari for this question.")
        return
    print_hadiths(results)


if __name__ == "__main__":
    main()
