"""Trace a derived artifact back to immutable source records."""

from __future__ import annotations


def trace(store, evidence_ids: list[str]) -> dict:
    ids = set(evidence_ids)
    documents = store.get_documents_by_ids(sorted(ids))
    found = {d["id"] for d in documents}
    return {"documents": documents, "missing_ids": sorted(ids - found),
            "sources": sorted({d["source"] for d in documents})}
