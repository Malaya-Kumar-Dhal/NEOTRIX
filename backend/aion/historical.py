"""Recompute a bounded intelligence snapshot using only evidence available by T."""
from __future__ import annotations

from .council import verify_opportunities
from .nexus import build_graph
from .oracle import forecast_signals
from .radar import detect_signals
from .stream_density import update_stream
from .synthesis import discover_opportunities
from .temporal_clusters import discover_clusters


def snapshot(store, as_of: str) -> dict:
    documents = store.list_documents(limit=10000, as_of=as_of)
    stream = update_stream(documents)
    signals = detect_signals(documents) + stream["clusters"]
    clusters = discover_clusters(documents)
    graph = build_graph(documents)
    forecasts = forecast_signals(signals)
    opportunities = verify_opportunities(discover_opportunities(signals, graph), documents)
    return {"as_of": as_of, "documents": len(documents), "signals": signals, "clusters": clusters,
            "stream_clusters": stream["clusters"],
            "graph": graph, "forecasts": forecasts, "opportunities": opportunities,
            "method": "recomputed at cutoff using publication, observation, and ingestion gates"}
