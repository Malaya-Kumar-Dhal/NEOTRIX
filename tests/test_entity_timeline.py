from neotrix import api
from neotrix.nexus import build_graph
from neotrix.storage import Store


def test_entity_timeline_respects_historical_cutoff(tmp_path, monkeypatch):
    store = Store(tmp_path / "graph.sqlite3")
    try:
        earlier = store.add_document({"source": "a", "title": "Quantum Battery", "text": "Research",
            "content_hash": "a", "published_at": "2025-01-01T00:00:00Z",
            "observed_at": "2025-01-02T00:00:00Z", "ingested_at": "2025-01-02T00:00:00Z"})
        store.add_document({"source": "b", "title": "Quantum Sensor", "text": "Research",
            "content_hash": "b", "published_at": "2025-03-01T00:00:00Z",
            "observed_at": "2025-03-02T00:00:00Z", "ingested_at": "2025-03-02T00:00:00Z"})
        monkeypatch.setattr(api, "get_store", lambda: store)
        node = next(item for item in build_graph(store.list_documents())["nodes"] if item["label"] == "Quantum")
        result = api.entity_timeline(node["id"], as_of="2025-02-01T00:00:00Z")
        assert [event["document_id"] for event in result["events"]] == [earlier["id"]]
    finally:
        store.close()
