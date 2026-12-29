"""Available analytical and optional model capabilities."""

from __future__ import annotations

import os
from importlib.util import find_spec

from .ai_provider import is_configured, status


def capabilities() -> list[dict]:
    return [
        {"id": "radar-term-cohorts", "kind": "signal_detection", "available": True,
         "execution": "local", "model": "volume-normalized term cohorts"},
        {"id": "chronos-tfidf", "kind": "retrieval", "available": find_spec("sklearn") is not None,
         "execution": "local", "model": "character n-gram TF-IDF with RRF"},
        {"id": "bge-small-en", "kind": "embedding", "available": find_spec("sentence_transformers") is not None,
         "execution": "optional local", "model": os.getenv("NEOTRIX_EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")},
        {"id": "ai-reasoning", "kind": "reasoning", "available": is_configured(),
         "execution": "optional remote", "model": status().get("active_model") or status().get("preferred_model")},
    ]
