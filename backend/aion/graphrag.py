"""Cutoff-safe hybrid retrieval and evidence-backed graph exploration."""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import UTC, datetime

from .chronos import query as hybrid_query
from .nexus import build_graph
from .storage import Store, utc


def _tokens(value: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{3,}", value.lower()))


def _stance(text: str, subject: str) -> str:
    """Only label an explicit local negation; otherwise leave the claim unresolved."""
    pattern = rf"\b{re.escape(subject)}\b.{{0,90}}?\b(is not|are not|does not|did not|failed to|no evidence of|cannot)\b"
    return "negative" if re.search(pattern, text, re.IGNORECASE | re.DOTALL) else "positive"


def explore(store: Store, *, as_of: str | None = None, node_id: str | None = None,
            max_hops: int = 2, limit: int = 100) -> dict:
    if as_of:
        as_of = utc(as_of)
    docs = store.list_documents(limit=10000, as_of=as_of)
    graph = build_graph(docs)
    nodes = graph["nodes"]
    edges = graph["edges"]
    if node_id:
        if node_id not in {n["id"] for n in nodes}:
            raise KeyError(node_id)
        visited = {node_id}
        frontier = {node_id}
        for _ in range(max_hops):
            frontier = {e["target"] if e["source"] in frontier else e["source"]
                        for e in edges if e["source"] in frontier or e["target"] in frontier} - visited
            visited |= frontier
        nodes = [n for n in nodes if n["id"] in visited]
        edges = [e for e in edges if e["source"] in visited and e["target"] in visited]
    nodes = nodes[:limit]
    allowed = {n["id"] for n in nodes}
    edges = [e for e in edges if e["source"] in allowed and e["target"] in allowed]
    return {"as_of": as_of, "nodes": nodes, "edges": edges,
            "candidate_links": [c for c in graph["candidate_links"]
                                if c["source"] in allowed and c["target"] in allowed],
            "limitations": graph["limitations"]}


def retrieve(store: Store, question: str, *, as_of: str | None = None,
             limit: int = 10, max_hops: int = 2) -> dict:
    if not question.strip():
        raise ValueError("A question is required")
    if as_of:
        as_of = utc(as_of)
    docs = store.list_documents(limit=10000, as_of=as_of)
    permitted = {d["id"]: d for d in docs}
    seeds = [d for d in hybrid_query(store, question, as_of=as_of, limit=max(20, limit * 3))
             if d["id"] in permitted]
    graph = build_graph(docs)
    nodes = {n["id"]: n for n in graph["nodes"]}
    adjacency: dict[str, list[dict]] = defaultdict(list)
    for edge in graph["edges"]:
        adjacency[edge["source"]].append(edge)
        adjacency[edge["target"]].append(edge)
    question_terms = _tokens(question)
    seed_ids = {d["id"] for d in seeds}
    start_nodes = [node_id for node_id, node in nodes.items()
                   if question_terms & _tokens(node["label"]) or seed_ids & set(node["evidence_ids"])]
    start_nodes.sort(key=lambda key: (-len(question_terms & _tokens(nodes[key]["label"])),
                                      -len(seed_ids & set(nodes[key]["evidence_ids"])), key))
    reference = datetime.fromisoformat(as_of) if as_of else datetime.now(UTC)
    paths = []
    for start in start_nodes[:20]:
        frontier = [(start, [start], [], 1.0)]
        while frontier:
            current, node_path, edge_path, strength = frontier.pop(0)
            if edge_path:
                support = set.intersection(*(set(edge["evidence_ids"]) for edge in edge_path))
                # A path may have separate evidence for each hop; preserve both.
                evidence = sorted(set().union(*(set(edge["evidence_ids"]) for edge in edge_path)) & permitted.keys())
                if evidence:
                    latest = max(permitted[e]["observed_at"] for e in evidence)
                    age_days = max(0, (reference - datetime.fromisoformat(latest)).total_seconds() / 86400)
                    temporal_weight = 1 / (1 + age_days / 365)
                    paths.append({"node_ids": node_path, "labels": [nodes[n]["label"] for n in node_path],
                                  "evidence_ids": evidence, "joint_evidence_ids": sorted(support),
                                  "hop_count": len(edge_path), "first_observed": min(e["first_observed"] for e in edge_path),
                                  "last_observed": latest,
                                  "score": round(strength * temporal_weight / len(edge_path) + min(len(evidence), 5) * .02, 5)})
            if len(edge_path) >= max_hops:
                continue
            for edge in sorted(adjacency[current], key=lambda item: -item["confidence"])[:20]:
                neighbor = edge["target"] if edge["source"] == current else edge["source"]
                if neighbor not in node_path:
                    frontier.append((neighbor, node_path + [neighbor], edge_path + [edge],
                                     strength * edge["confidence"] * .8))
    paths.sort(key=lambda p: (-p["score"], p["hop_count"], p["node_ids"]))
    paths = paths[:max(20, limit * 3)]
    scores = {d["id"]: 1 / (60 + rank + 1) for rank, d in enumerate(seeds)}
    reasons: dict[str, list[str]] = defaultdict(list)
    for d in seeds:
        reasons[d["id"]].append("hybrid_search")
    for rank, path in enumerate(paths):
        for doc_id in path["evidence_ids"]:
            scores[doc_id] = scores.get(doc_id, 0) + 1 / (60 + rank + 1)
            reasons[doc_id].append("graph_path")
    evidence = []
    for doc_id in sorted(scores, key=lambda key: (-scores[key], key))[:limit]:
        doc = permitted[doc_id]
        evidence.append({"document": doc, "score": round(scores[doc_id], 6),
                         "retrieval": sorted(set(reasons[doc_id])),
                         "provenance": {"id": doc_id, "source": doc["source"],
                                        "published_at": doc["published_at"], "observed_at": doc["observed_at"],
                                        "ingested_at": doc["ingested_at"], "content_hash": doc["content_hash"]}})
    # Agreement is reported only for documents that mention the same named entity.
    agreements = []
    for node in graph["nodes"]:
        related = [permitted[i] for i in node["evidence_ids"] if i in scores]
        if len(related) < 2:
            continue
        positive = [d["id"] for d in related if _stance(d["title"] + " " + d["text"], node["label"]) == "positive"]
        negative = [d["id"] for d in related if d["id"] not in positive]
        if positive and negative:
            agreements.append({"entity": node["label"], "relation": "possible_contradiction",
                               "positive_evidence_ids": positive, "negative_evidence_ids": negative,
                               "method": "explicit local negation heuristic; requires review"})
        elif len({d["source"] for d in related}) > 1:
            agreements.append({"entity": node["label"], "relation": "possible_corroboration",
                               "evidence_ids": [d["id"] for d in related],
                               "method": "independent-source entity overlap; claim equivalence unverified"})
    return {"question": question, "as_of": as_of, "evidence": evidence, "paths": paths,
            "agreements": agreements[:50], "candidate_links": graph["candidate_links"][:20],
            "method": "lexical/sparse/dense reciprocal rank fusion plus observed graph paths",
            "limitations": "Co-occurrence and negation heuristics do not establish causation or factual contradiction."}
