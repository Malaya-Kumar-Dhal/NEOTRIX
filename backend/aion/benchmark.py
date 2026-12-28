"""Deterministic synthetic benchmark; results are diagnostic, not predictive claims."""
from __future__ import annotations

import json
import tempfile
import time
import tracemalloc
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .chronos import query
from .dense_memory import DenseMemory
from .evaluation import replay_counts
from .forecast_lab import compare_models
from .forge_pipeline import SolutionSpec, execute_pipeline
from .nexus import build_graph
from .radar import detect_signals
from .storage import Store
from .temporal_clusters import discover_clusters


def fixture() -> list[dict]:
    start = datetime(2025, 1, 1, tzinfo=UTC)
    docs = []
    for index in range(36):
        positive = index >= 20 and index % 2 == 0
        title = "Quantum battery storage" if positive else "Agricultural soil monitoring"
        stamp = (start + timedelta(days=index)).isoformat()
        docs.append({"source": f"source_{index % 3}", "title": title,
                     "text": f"{title} study with measured observations", "published_at": stamp,
                     "observed_at": stamp, "ingested_at": stamp,
                     "content_hash": f"fixture_{index}"})
    return docs


def run_benchmark() -> dict:
    tracemalloc.start()
    started = time.perf_counter()
    with tempfile.TemporaryDirectory() as directory:
        store = Store(Path(directory) / "benchmark.sqlite3")
        documents = [store.add_document(d) for d in fixture()]
        signals = detect_signals(documents)
        identified = {s["label"] for s in signals}
        truth = {"quantum", "battery", "storage"}
        true_positive = len(identified & truth)
        precision = true_positive / len(identified) if identified else 0
        recall = true_positive / len(truth)
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0
        graph = build_graph(documents)
        clusters = discover_clusters(documents)
        next_clusters = discover_clusters(documents, clusters)
        stability = (len({c["id"] for c in clusters} & {c["id"] for c in next_clusters}) /
                     len(clusters)) if clusters else None
        replay = replay_counts(documents, horizon_days=7, min_history_days=14)
        forecast = compare_models([1, 2, 1, 3, 2, 4, 3, 5, 4, 6, 5, 7])
        memory = DenseMemory(store)
        indexed = memory.index(documents)
        dense = memory.search("quantum energy storage", limit=5)
        relevant = {d["id"] for d in documents if "Quantum" in d["title"]}
        memory.close()
        hybrid = query(store, "quantum energy storage", limit=5)
        retrieval = {"dense_recall_at_5": len({d["id"] for d in dense} & relevant) / len(relevant),
                     "hybrid_recall_at_5": len({d["id"] for d in hybrid} & relevant) / len(relevant),
                     "dense_reciprocal_rank": next((1 / rank for rank, d in enumerate(dense, 1)
                                                    if d["id"] in relevant), 0),
                     "hybrid_reciprocal_rank": next((1 / rank for rank, d in enumerate(hybrid, 1)
                                                     if d["id"] in relevant), 0)}
        pipeline = SolutionSpec.model_validate({"title": "Synthetic analytical application",
                                                "input_columns": ["value"],
                                                "steps": [{"op": "simulation", "column": "value"}]})
        forge_success = execute_pipeline(pipeline, [{"value": 1}, {"value": 2}])["status"] == "executed"
        store.close()
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {"dataset": "deterministic synthetic fixture", "seed": 42, "documents": len(documents),
            "signal_precision": round(precision, 4), "signal_recall": round(recall, 4),
            "signal_f1": round(f1, 4), "signal_false_positives": len(identified - truth),
            "cluster_count": len(clusters), "cluster_identity_stability": stability,
            "graph_nodes": len(graph["nodes"]), "graph_observed_edges": len(graph["edges"]),
            "replay": replay, "forecast_model_comparisons": forecast["model_comparisons"],
            "retrieval": retrieval, "indexed_vectors": indexed["available"],
            "forge_execution_success": forge_success,
            "runtime_seconds": round(time.perf_counter() - started, 3),
            "python_tracemalloc_peak_mb": round(peak / 1024**2, 3)}


if __name__ == "__main__":
    print(json.dumps(run_benchmark(), indent=2))
