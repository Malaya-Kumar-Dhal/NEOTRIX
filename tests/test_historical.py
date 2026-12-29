from neotrix.historical import snapshot
from neotrix.storage import Store


def test_snapshot_does_not_see_future_or_late_ingestion(tmp_path):
    store = Store(tmp_path / "snapshot.sqlite3")
    store.add_document({"source": "a", "title": "Known", "text": "Known signal",
                        "content_hash": "a", "published_at": "2025-01-01T00:00:00Z",
                        "observed_at": "2025-01-01T00:00:00Z", "ingested_at": "2025-01-02T00:00:00Z"})
    store.add_document({"source": "b", "title": "Late", "text": "Late signal",
                        "content_hash": "b", "published_at": "2025-01-01T00:00:00Z",
                        "observed_at": "2025-01-01T00:00:00Z", "ingested_at": "2025-02-02T00:00:00Z"})
    store.add_document({"source": "c", "title": "Future", "text": "Future signal",
                        "content_hash": "c", "published_at": "2025-03-01T00:00:00Z",
                        "observed_at": "2025-01-01T00:00:00Z", "ingested_at": "2025-01-02T00:00:00Z"})
    assert snapshot(store, "2025-01-15T00:00:00Z")["documents"] == 1
