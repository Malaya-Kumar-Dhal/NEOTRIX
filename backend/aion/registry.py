"""Available analytical and optional model capabilities."""

from __future__ import annotations

import os
from importlib.util import find_spec


def capabilities() -> list[dict]:
    return [
        {"id": "radar-term-cohorts", "kind": "signal_detection", "available": True,
         "execution": "local", "model": "volume-normalized term cohorts"},
        {"id": "chronos-tfidf", "kind": "retrieval", "available": find_spec("sklearn") is not None,
         "execution": "local", "model": "character n-gram TF-IDF with RRF"},
        {"id": "bge-small-en", "kind": "embedding", "available": find_spec("sentence_transformers") is not None,
         "execution": "optional local", "model": os.getenv("AION_EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")},
        {"id": "groq-reasoning", "kind": "reasoning", "available": bool(os.getenv("GROQ_API_KEY")),
         "execution": "optional remote", "model": os.getenv("GROQ_MODEL") or None},
    ]
