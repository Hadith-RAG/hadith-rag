"""
retriever.tree — PageIndex-style, vectorless, reasoning-based retrieval.

Building block: self-contained. Delete this package (and set RETRIEVAL_MODE=vector)
and the original vector pipeline is unaffected.
"""

from retriever.tree.search import TreeRetriever

__all__ = ["TreeRetriever"]
