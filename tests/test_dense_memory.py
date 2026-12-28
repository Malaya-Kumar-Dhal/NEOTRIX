from hashlib import sha256

import numpy as np
from aion import dense_memory
from aion.storage import Store


class FakeEncoder:
    def get_embedding_dimension(self):
        return 3

    def encode(self, texts, **_):
        vectors = []
        for text in texts:
            digest = sha256(text.encode()).digest()
            vector = np.array([digest[0] + 1, digest[1] + 1, digest[2] + 1], dtype=float)
            vectors.append(vector / np.linalg.norm(vector))
        return np.array(vectors)


def test_dense_memory_persists_and_obeys_availability(tmp_path, monkeypatch):
    monkeypatch.setattr(dense_memory, "_encoder", FakeEncoder)
    store = Store(tmp_path / "evidence.sqlite3")
    early = store.add_document({"source": "fixture", "title": "Early battery", "text": "Battery research",
                                "content_hash": "early", "observed_at": "2024-01-01T00:00:00Z",
                                "ingested_at": "2024-01-02T00:00:00Z"})
    store.add_document({"source": "fixture", "title": "Later battery", "text": "Battery production",
                        "content_hash": "later", "observed_at": "2024-02-01T00:00:00Z",
                        "ingested_at": "2024-02-02T00:00:00Z"})
    path = tmp_path / "vectors"
    memory = dense_memory.DenseMemory(store, path)
    assert memory.index()["indexed"] == 2
    assert memory.index()["indexed"] == 0
    memory.close()
    reopened = dense_memory.DenseMemory(store, path)
    results = reopened.search("battery", as_of="2024-01-15T00:00:00Z")
    assert [item["id"] for item in results] == [early["id"]]
    assert reopened.search("battery", as_of="2024-01-01T12:00:00Z") == []
    reopened.close()


def test_dense_cutoff_reaches_beyond_recent_hits(tmp_path, monkeypatch):
    monkeypatch.setattr(dense_memory, "_encoder", FakeEncoder)
    store = Store(tmp_path / "cutoff.sqlite3")
    early = store.add_document({"source": "fixture", "title": "Old", "text": "Old evidence",
                                "content_hash": "old", "observed_at": "2024-01-01T00:00:00Z",
                                "ingested_at": "2024-01-02T00:00:00Z"})
    for index in range(101):
        store.add_document({"source": "fixture", "title": f"New {index}", "text": "New evidence",
                            "content_hash": f"new-{index}", "observed_at": "2024-02-01T00:00:00Z",
                            "ingested_at": "2024-02-02T00:00:00Z"})
    memory = dense_memory.DenseMemory(store, tmp_path / "vectors")
    memory.index()
    assert [d["id"] for d in memory.search("Old evidence", as_of="2024-01-15T00:00:00Z", limit=1)] == [early["id"]]
    memory.close()
