import pytest
from neotrix import api, graphrag
from neotrix.storage import Store
from fastapi import HTTPException


def test_cutoff_paths_provenance_and_agreement(tmp_path, monkeypatch):
    store = Store(tmp_path / "graph.sqlite3")
    def add(source, title, text, day):
        return store.add_document({"source": source, "title": title, "text": text,
                                   "content_hash": source + title,
                                   "observed_at": f"2024-01-{day:02d}T00:00:00Z",
                                   "published_at": f"2024-01-{day:02d}T00:00:00Z",
                                   "ingested_at": f"2024-01-{day+1:02d}T00:00:00Z"})
    first = add("a", "Alpha Beta", "Alpha Beta works together.", 1)
    second = add("b", "Beta Gamma", "Beta Gamma works together.", 2)
    late = add("c", "Alpha Gamma", "Alpha Gamma is not connected.", 20)
    monkeypatch.setattr(graphrag, "hybrid_query", lambda store, question, as_of=None, limit=20:
                        store.list_documents(as_of=as_of, limit=limit))
    cutoff = "2024-01-10T00:00:00Z"
    result = graphrag.retrieve(store, "Alpha Gamma", as_of=cutoff)
    assert late["id"] not in {e["document"]["id"] for e in result["evidence"]}
    assert {first["id"], second["id"]} <= {e["document"]["id"] for e in result["evidence"]}
    assert any(p["hop_count"] == 2 for p in result["paths"])
    assert all(e["provenance"]["content_hash"] for e in result["evidence"])
    graph = graphrag.explore(store, as_of=cutoff)
    assert all(late["id"] not in n["evidence_ids"] for n in graph["nodes"])
    assert graphrag.retrieve(store, "Alpha", as_of="2024-01-01T12:00:00Z")["evidence"] == []


def test_graphrag_api_cutoff_and_node_validation(tmp_path, monkeypatch):
    store = Store(tmp_path / "api.sqlite3")
    store.add_document({"source": "fixture", "title": "Alpha Beta", "text": "Alpha Beta partnership",
                        "content_hash": "one", "observed_at": "2024-01-01T00:00:00Z",
                        "ingested_at": "2024-01-02T00:00:00Z"})
    monkeypatch.setattr(api, "get_store", lambda: store)
    monkeypatch.setattr(graphrag, "hybrid_query", lambda store, question, as_of=None, limit=20:
                        store.list_documents(as_of=as_of, limit=limit))
    assert api.graphrag_explore(as_of="2024-01-01T12:00:00Z")["nodes"] == []
    assert api.graphrag_explore(as_of="2024-01-03T00:00:00Z")["edges"]
    with pytest.raises(HTTPException) as error:
        api.graphrag_explore(node_id="unknown")
    assert error.value.status_code == 404
    assert api.graphrag_search(q="Alpha", as_of="2024-01-03T00:00:00Z")["evidence"]
    with pytest.raises(HTTPException) as error:
        api.graphrag_search(q=" ")
    assert error.value.status_code == 422
