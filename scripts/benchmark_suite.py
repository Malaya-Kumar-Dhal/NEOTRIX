"""Reproducible controlled benchmark; writes measurements, never estimates missing results."""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from neotrix import config  # noqa: E402 - load environment before disabling optional AI
from neotrix.chronos import query  # noqa: E402
from neotrix.council_graph import investigate  # noqa: E402
from neotrix.dense_memory import DenseMemory  # noqa: E402
from neotrix.evaluation import replay_counts  # noqa: E402
from neotrix.orchestrator import run_analysis  # noqa: E402
from neotrix.perception import ingest_bytes  # noqa: E402
from neotrix.storage import Store  # noqa: E402


def retrieval_metrics(ranked: list[str], relevant: set[str], k: int = 5) -> dict:
    top = ranked[:k]
    hits = [1 if identity in relevant else 0 for identity in top]
    precision = sum(hits) / k
    recall = sum(hits) / len(relevant) if relevant else 0.0
    reciprocal_rank = next((1 / (index + 1) for index, identity in enumerate(ranked)
                            if identity in relevant), 0.0)
    from math import log2

    dcg = sum(hit / log2(index + 2) for index, hit in enumerate(hits))
    ideal = sum(1 / log2(index + 2) for index in range(min(k, len(relevant))))
    return {"precision_at_5": round(precision, 4), "recall_at_5": round(recall, 4),
            "mrr": round(reciprocal_rank, 4), "ndcg_at_5": round(dcg / ideal, 4) if ideal else 0.0}


def main() -> None:
    os.environ["NEOTRIX_AI_ENABLED"] = "false"
    os.environ["HF_HUB_OFFLINE"] = "1"
    started = time.perf_counter()
    fixture = ROOT / "TEST_DATA" / "temporal_trends.csv"
    with TemporaryDirectory(prefix="neotrix-benchmark-") as temporary:
        store = Store(Path(temporary) / "benchmark.sqlite3")
        try:
            ingest_bytes(store, fixture.name, fixture.read_bytes())
            documents = store.list_documents(limit=10000)
            relevant = {doc["id"] for doc in documents if "battery" in doc["title"].lower()}
            question = "grid scale battery research"
            result = run_analysis(store)
            tick = time.perf_counter()
            hybrid = query(store, question, limit=20)
            hybrid_ms = round((time.perf_counter() - tick) * 1000, 2)
            keyword = sorted(documents, key=lambda doc: sum(term in doc["title"].lower()
                              for term in question.split()), reverse=True)
            cluster_items = store.list_artifacts("clusters", 1)[0]["payload"]["items"]
            coherence = (round(sum(item["coherence"] for item in cluster_items) / len(cluster_items), 4)
                         if cluster_items else None)
            silhouette = None
            assignments = {identity: index for index, item in enumerate(cluster_items)
                           for identity in item["evidence_ids"]}
            selected = [index for index, doc in enumerate(documents) if doc["id"] in assignments]
            labels = [assignments[documents[index]["id"]] for index in selected]
            if len(set(labels)) > 1 and len(selected) > len(set(labels)):
                from sklearn.metrics import silhouette_score

                memory = DenseMemory(store)
                try:
                    vectors = memory.vectors_for(documents)
                finally:
                    memory.close()
                silhouette = round(float(silhouette_score(vectors[selected], labels, metric="cosine")), 4)
            opportunities = store.list_artifacts("opportunities", 1)[0]["payload"]["items"]
            agent = None
            if opportunities:
                agent = investigate(opportunities[0], documents, Path(temporary) / "council.sqlite3",
                                    "benchmark", max_reviews=1)
            # Controlled historical fixture: synthetic availability follows publication by one day.
            # The normal ingestion timestamps are deliberately left untouched in the database.
            historical = []
            for doc in documents:
                if not doc.get("published_at"):
                    continue
                available = datetime.fromisoformat(doc["published_at"]).astimezone(UTC) + timedelta(days=1)
                historical.append({**doc, "observed_at": available.isoformat(),
                                   "ingested_at": available.isoformat()})
            replay = replay_counts(historical, horizon_days=7, min_history_days=14)
            output = {
                "measured_at": datetime.now(UTC).isoformat(), "fixture": str(fixture.relative_to(ROOT)),
                "scope": "controlled synthetic benchmark; no remote AI and no representative global universe",
                "documents": len(documents), "runtime_seconds": round(time.perf_counter() - started, 3),
                "retrieval": {"hybrid": retrieval_metrics([doc["id"] for doc in hybrid], relevant),
                              "keyword_baseline": retrieval_metrics([doc["id"] for doc in keyword], relevant),
                              "hybrid_latency_ms": hybrid_ms},
                "analysis": {key: result[key] for key in ("signals", "clusters", "forecasts", "opportunities")},
                "clusters": {"mean_coherence": coherence, "silhouette_cosine": silhouette},
                "historical_replay": replay,
                "agent": {"status": agent["status"], "mode": agent["mode"],
                          "findings": len(agent["findings"]), "review_rounds": agent["review_rounds"]}
                         if agent else {"status": "not_applicable", "reason": "no opportunity detected"},
                "unmeasured": ["real-world lead time",
                               "forecast interval coverage on this fixture", "numerical grounding accuracy"],
            }
            destination = ROOT / "reports" / "benchmark_suite.json"
            destination.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
            print(json.dumps(output, indent=2))
        finally:
            store.close()


if __name__ == "__main__":
    main()
