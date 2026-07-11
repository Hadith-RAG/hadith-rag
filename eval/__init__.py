"""
eval — accuracy evaluation harness for HadithRAG (Phase D).

Inspired by OpenDataBox/MemoryData: one harness, consistent metrics, comparable
runs across retrieval methods. Building block — delete this folder and nothing
else breaks.

    python -m eval.run --method tree     # or vector / hybrid
    python -m eval.report                 # head-to-head accuracy table
"""
