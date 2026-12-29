"""Evidence-backed BGE/HDBSCAN temporal document clusters."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256

import hdbscan
import numpy as np
from scipy.optimize import linear_sum_assignment

from .dense_memory import _encoder


def discover_clusters(documents: list[dict], previous: list[dict] | None = None,
                      *, min_cluster_size: int = 2, vectors: np.ndarray | None = None) -> list[dict]:
    dated_indices = [index for index, doc in enumerate(documents)
                     if doc.get("id") and (doc.get("published_at") or doc.get("observed_at"))]
    dated = [documents[index] for index in dated_indices]
    if len(dated) < min_cluster_size:
        return []
    if vectors is None:
        texts = [f"{d.get('title', '')} {d.get('text', '')[:2000]}" for d in dated]
        cluster_base = np.asarray(_encoder().encode(texts, batch_size=32, normalize_embeddings=True,
                                                     show_progress_bar=False), dtype=np.float32)
    else:
        if len(vectors) != len(documents):
            raise ValueError("Embedding vectors must align with the input document list")
        cluster_base = np.asarray(vectors, dtype=np.float32)[dated_indices]
    # HDBSCAN's generic high dimensional path can allocate quadratic distance
    # work for the 10k document analysis limit. A compact PCA projection keeps
    # the normalized semantic geometry useful while making the KD-tree MST
    # implementation practical at that scale. Keep tiny inputs exact for
    # predictable results and simple evidence sets.
    cluster_vectors = cluster_base
    if len(dated) > 2000 and cluster_base.shape[1] > 48:
        from sklearn.decomposition import PCA

        cluster_vectors = PCA(n_components=48, svd_solver="randomized", random_state=0).fit_transform(cluster_base)
        norms = np.linalg.norm(cluster_vectors, axis=1, keepdims=True)
        cluster_vectors = cluster_vectors / np.maximum(norms, 1e-12)
    labels = hdbscan.HDBSCAN(min_cluster_size=min_cluster_size, min_samples=1,
                             metric="euclidean", algorithm="boruvka_kdtree",
                             approx_min_span_tree=True, core_dist_n_jobs=-1).fit_predict(cluster_vectors)
    if len(dated) == min_cluster_size and np.all(labels == -1) and np.allclose(
            cluster_vectors, cluster_vectors[0], atol=1e-6):
        labels = np.zeros(len(dated), dtype=int)
    volume = Counter((d.get("published_at") or d.get("observed_at"))[:7] for d in dated)
    groups = []
    for label in sorted(set(labels) - {-1}):
        indices = np.flatnonzero(labels == label)
        members = [dated[i] for i in indices]
        centroid = cluster_base[indices].mean(axis=0)
        centroid /= max(float(np.linalg.norm(centroid)), 1e-12)
        monthly = Counter((d.get("published_at") or d.get("observed_at"))[:7] for d in members)
        periods = sorted(volume)
        rates = [monthly[p] / volume[p] for p in periods]
        growth = rates[-1] - rates[-2] if len(rates) > 1 else 0.0
        coherence = float(np.mean(cluster_base[indices] @ centroid))
        source_count = len({d["source"] for d in members})
        domains = {str(d.get("metadata", {}).get("domain")) for d in members
                   if d.get("metadata", {}).get("domain")}
        novelty = 1 - len(members) / len(dated)
        change_point = False
        if len(rates) >= 4:
            import ruptures as rpt

            breakpoints = rpt.Pelt(model="l2", min_size=2).fit(np.array(rates).reshape(-1, 1)).predict(pen=0.01)
            change_point = len(breakpoints) > 1
        evidence_ids = sorted(d["id"] for d in members)
        title_terms = Counter(word.lower() for d in members for word in d.get("title", "").split()
                              if len(word) > 3)
        groups.append({"id": "cluster_" + sha256(evidence_ids[0].encode()).hexdigest()[:12],
                       "label": title_terms.most_common(1)[0][0] if title_terms else "topic",
                       "evidence_ids": evidence_ids, "centroid": centroid.round(6).tolist(),
                       "monthly_counts": dict(sorted(monthly.items())),
                       "monthly_source_volume": dict(sorted(volume.items())),
                       "source_diversity": source_count, "coherence": round(coherence, 4),
                       "independent_corroboration": round(min(1.0, source_count / 3), 4),
                       "domain_diversity": len(domains),
                       "cross_domain_convergence": len(domains) >= 2,
                       "growth": round(growth, 4), "novelty": round(novelty, 4),
                       "change_point": change_point,
                       "confidence_components": {"coherence": round(coherence, 4),
                                                 "source_corroboration": round(min(1.0, source_count / 3), 4),
                                                 "normalized_growth": round(max(0, growth), 4),
                                                 "change_point": change_point},
                       "score": round(100 * (.3 * max(0, growth) + .25 * coherence + .2 * novelty
                                              + .15 * min(1, source_count / 3) + .1 * change_point), 2),
                       "first_seen": min(d.get("published_at") or d["observed_at"] for d in members),
                       "last_seen": max(d.get("published_at") or d["observed_at"] for d in members),
                       "method": "BGE embeddings; HDBSCAN; monthly volume normalization; PELT",
                       "lifecycle": "birth"})
    old = [item for item in (previous or []) if item.get("centroid")]
    matched_old = set()
    if old and groups:
        similarity = np.array([[float(np.dot(a["centroid"], b["centroid"]))
                                for b in groups] for a in old])
        rows, cols = linear_sum_assignment(-similarity)
        for row, col in zip(rows, cols):
            if similarity[row, col] < 0.78:
                continue
            prior, current = old[row], groups[col]
            matched_old.add(row)
            current["id"] = prior["id"]
            current["centroid_similarity"] = round(float(similarity[row, col]), 4)
            current["semantic_drift"] = round(1 - float(similarity[row, col]), 4)
            current["lifecycle"] = ("revival" if prior.get("lifecycle") == "dormant" else
                                    "growth" if len(current["evidence_ids"]) > len(prior["evidence_ids"]) else
                                    "decline" if len(current["evidence_ids"]) < len(prior["evidence_ids"]) else
                                    "stable")
        for col, current in enumerate(groups):
            related = [old[row]["id"] for row in range(len(old)) if similarity[row, col] >= .78]
            if len(related) > 1:
                current["merged_from"] = sorted(set(related) - {current["id"]})
            if current["lifecycle"] == "birth" and related:
                current["split_from"] = related[0]
    for row, prior in enumerate(old):
        if row not in matched_old and prior.get("missing_runs", 0) < 2:
            groups.append({**prior, "lifecycle": "dormant", "missing_runs": prior.get("missing_runs", 0) + 1,
                           "score": 0, "method": prior.get("method", "BGE embeddings; HDBSCAN")})
    return sorted(groups, key=lambda item: -item["score"])
