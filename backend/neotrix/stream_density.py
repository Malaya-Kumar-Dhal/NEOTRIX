"""Incremental fading microclusters for time-ordered semantic evidence streams."""
from __future__ import annotations

import math
from collections import Counter
from datetime import datetime
from hashlib import sha256

import numpy as np

from .dense_memory import _encoder


def _stamp(doc: dict) -> str:
    return doc.get("published_at") or doc.get("observed_at") or doc.get("ingested_at") or ""


def update_stream(documents: list[dict], previous: dict | None = None, *, radius: float = .18,
                  max_microclusters: int = 500, vectors: np.ndarray | None = None) -> dict:
    """Update bounded DenStream-style fading microclusters using only unseen IDs.

    This is a CPU-friendly equivalent, not an implementation of the DenStream
    reference algorithm. Its radius and decay are explicit and deterministic.
    """
    if not 0 < radius < 1 or max_microclusters < 2:
        raise ValueError("Invalid stream density bounds")
    state = previous or {"microclusters": [], "seen_ids": []}
    seen = set(state.get("seen_ids", []))
    micro = [dict(item) for item in state.get("microclusters", [])]
    dropped = 0
    incoming = sorted((d for d in documents if d.get("id") and d["id"] not in seen and _stamp(d)),
                      key=lambda d: (_stamp(d), d["id"]))[:10000]
    if incoming:
        if vectors is None:
            texts = [f"{d.get('title', '')} {d.get('text', '')[:2000]}" for d in incoming]
            incoming_vectors = np.asarray(_encoder().encode(texts, batch_size=32, normalize_embeddings=True,
                                                             show_progress_bar=False), dtype=float)
        else:
            if len(vectors) != len(documents):
                raise ValueError("Embedding vectors must align with the input document list")
            row_by_id = {doc["id"]: index for index, doc in enumerate(documents)}
            incoming_vectors = np.asarray(vectors, dtype=float)[[row_by_id[d["id"]] for d in incoming]]
        for doc, vector in zip(incoming, incoming_vectors):
            norm = float(np.linalg.norm(vector))
            if norm == 0:
                dropped += 1
                continue
            vector /= norm
            seen.add(doc["id"])
            timestamp = _stamp(doc)
            choices = [(1 - float(np.dot(vector, item["centroid"])), i) for i, item in enumerate(micro)]
            best = min(choices, default=(float("inf"), -1))
            if best[0] <= radius:
                item = micro[best[1]]
                prior = np.asarray(item["centroid"], dtype=float)
                age = max(0, (datetime.fromisoformat(timestamp) -
                              datetime.fromisoformat(item["last_seen"])).total_seconds() / 86400)
                weight = item["weight"] * math.exp(-age / 180)
                updated = (prior * weight + vector) / (weight + 1)
                updated /= max(float(np.linalg.norm(updated)), 1e-12)
                item["semantic_drift"] = round(1 - float(np.dot(prior, updated)), 5)
                item["centroid"] = updated.round(6).tolist()
                item["weight"] = round(weight + 1, 5)
                item["last_seen"] = max(item["last_seen"], timestamp)
                item["evidence_ids"].append(doc["id"])
                item["sources"].append(doc.get("source", "unknown"))
                item["months"].append(timestamp[:7])
                item["titles"].append(doc.get("title", ""))
                domain = (doc.get("metadata") or {}).get("domain")
                if domain:
                    item["domains"].append(str(domain))
            elif len(micro) < max_microclusters:
                domain = (doc.get("metadata") or {}).get("domain")
                micro.append({"id": "stream_" + sha256(doc["id"].encode()).hexdigest()[:12],
                              "centroid": vector.round(6).tolist(), "weight": 1.0,
                              "evidence_ids": [doc["id"]], "sources": [doc.get("source", "unknown")],
                              "months": [timestamp[:7]], "titles": [doc.get("title", "")],
                              "domains": [str(domain)] if domain else [],
                              "first_seen": timestamp, "last_seen": timestamp,
                              "semantic_drift": 0.0})
            else:
                dropped += 1
    volumes = Counter(_stamp(d)[:7] for d in documents if _stamp(d))
    clusters = []
    for item in micro:
        if len(item["evidence_ids"]) < 2:
            continue
        monthly = Counter(item["months"])
        periods = sorted(volumes)
        rates = [monthly[p] / max(1, volumes[p]) for p in periods]
        growth = rates[-1] - rates[-2] if len(rates) > 1 else 0.0
        corroboration = min(1, len(set(item["sources"])) / 3)
        titles = Counter(word.lower() for title in item["titles"] for word in title.split() if len(word) > 3)
        score = round(100 * (.4 * min(1, max(0, growth)) + .35 * corroboration +
                             .25 * min(1, item["weight"] / 5)), 2)
        clusters.append({"id": item["id"], "label": titles.most_common(1)[0][0] if titles else "topic",
                         "evidence_ids": sorted(set(item["evidence_ids"])), "centroid": item["centroid"],
                         "monthly_counts": dict(sorted(monthly.items())),
                         "monthly_source_volume": dict(sorted(volumes.items())),
                         "source_diversity": len(set(item["sources"])),
                         "independent_corroboration": round(corroboration, 4),
                         "domain_diversity": len(set(item["domains"])),
                         "cross_domain_convergence": len(set(item["domains"])) >= 2,
                         "semantic_drift": item["semantic_drift"], "growth": round(growth, 4),
                         "score": score, "first_seen": item["first_seen"], "last_seen": item["last_seen"],
                         "lifecycle": "growth" if growth > .1 else "stable",
                         "confidence_components": {"normalized_growth": round(max(0, growth), 4),
                                                   "source_corroboration": round(corroboration, 4),
                                                   "density_weight": round(min(1, item["weight"] / 5), 4)},
                         "method": "incremental fading semantic microclusters; volume-normalized activity"})
    return {"clusters": sorted(clusters, key=lambda item: -item["score"]),
            "state": {"microclusters": micro, "seen_ids": sorted(seen)},
            "indexed_new": len(incoming) - dropped,
            "dropped_due_to_capacity": dropped,
            "method": "bounded DenStream-style microcluster approximation"}
