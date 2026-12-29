from hashlib import sha256

import numpy as np
from neotrix import dense_memory
from neotrix.storage import Store


def test_hosted_qdrant_uses_server_side_credentials(tmp_path, monkeypatch):
    import qdrant_client

    captured = {}

    class Client:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        def close(self):
            pass

    monkeypatch.setenv("NEOTRIX_QDRANT_URL", "https://vectors.example.org")
    monkeypatch.setenv("NEOTRIX_QDRANT_API_KEY", "server-only-key")
    monkeypatch.setattr(qdrant_client, "QdrantClient", Client)
    store = Store(tmp_path / "hosted.sqlite3")
    try:
        memory = dense_memory.DenseMemory(store)
        assert captured["url"] == "https://vectors.example.org"
        assert captured["api_key"] == "server-only-key"
        assert memory.path is None
        memory.close()
    finally:
        store.close()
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


def test_dense_index_reports_real_batch_progress(tmp_path, monkeypatch):
    monkeypatch.setattr(dense_memory, "_encoder", FakeEncoder)
    store = Store(tmp_path / "progress.sqlite3")
    for index in range(3):
        store.add_document({"source": "fixture", "title": f"Record {index}", "text": "evidence",
                            "content_hash": str(index)})
    reports = []
    memory = dense_memory.DenseMemory(store, tmp_path / "vectors")
    memory.index(batch_size=1, progress=reports.append)
    assert any("0/3 (0.0%)" in report["stage"] for report in reports)
    assert any("3/3 (100%)" in report["stage"] for report in reports)
    memory.close()


def test_qdrant_default_path_isolated_by_configured_database(tmp_path):
    first = Store(tmp_path / "first.sqlite3")
    second = Store(tmp_path / "second.sqlite3")
    first_memory = dense_memory.DenseMemory(first)
    second_memory = dense_memory.DenseMemory(second)
    assert first_memory.path != second_memory.path
    assert first_memory.path == tmp_path / "first.qdrant"
    first_memory.close()
    second_memory.close()
    first.close()
    second.close()


def test_dense_index_checkpoint_can_cancel_between_batches(tmp_path, monkeypatch):
    monkeypatch.setattr(dense_memory, "_encoder", FakeEncoder)
    store = Store(tmp_path / "cancel.sqlite3")
    for index in range(3):
        store.add_document({"source": "fixture", "title": f"Record {index}", "text": "evidence",
                            "content_hash": str(index)})
    memory = dense_memory.DenseMemory(store, tmp_path / "vectors")
    seen = []

    def cancel_after_first_batch(progress):
        seen.append(progress["stage"])
        if "1/3" in progress["stage"]:
            raise RuntimeError("cancel checkpoint")

    try:
        memory.index(batch_size=1, progress=cancel_after_first_batch)
    except RuntimeError as exc:
        assert str(exc) == "cancel checkpoint"
    else:
        raise AssertionError("Cancellation callback was not invoked")
    assert any("1/3 (33.3%)" in item for item in seen)
    assert memory.client.count(memory.collection).count == 1
    memory.close()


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
