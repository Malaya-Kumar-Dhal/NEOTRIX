import numpy as np
from aion import temporal_clusters


class Encoder:
    def encode(self, texts, **_):
        return np.array([[1.0, 0.0] if "Battery" in text else [0.0, 1.0]
                         for text in texts], dtype=np.float32)


def test_temporal_cluster_identity_and_evidence(monkeypatch):
    monkeypatch.setattr(temporal_clusters, "_encoder", Encoder)
    docs = [{"id": str(i), "source": f"source{i % 2}", "title": title,
             "text": title, "published_at": f"2025-0{i + 1}-01T00:00:00Z"}
            for i, title in enumerate(["Battery cell", "Battery plant", "Solar array", "Solar panel"])]
    first = temporal_clusters.discover_clusters(docs)
    assert len(first) == 2
    assert all(len(item["evidence_ids"]) == 2 for item in first)
    assert all(item["method"].startswith("BGE") for item in first)
    second = temporal_clusters.discover_clusters(docs, first)
    assert {item["id"] for item in second} == {item["id"] for item in first}
    assert all(item["lifecycle"] == "stable" for item in second)
