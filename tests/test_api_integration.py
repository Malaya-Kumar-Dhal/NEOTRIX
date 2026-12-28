from aion import api
from aion.storage import Store
from fastapi.testclient import TestClient


def test_ingest_analyze_and_read_back(tmp_path, monkeypatch):
    store = Store(tmp_path / "integration.sqlite3")
    monkeypatch.setattr(api, "get_store", lambda: store)
    client = TestClient(api.app)
    csv = (
        "title,text,published_at,observed_at\n"
        "Alpha,Quantum battery consortium,2024-01-01,2024-01-02\n"
        "Beta,Quantum battery trial,2024-02-01,2024-02-02\n"
        "Gamma,Quantum storage consortium,2024-02-03,2024-02-04\n"
    )
    response = client.post("/api/ingest", files={"file": ("sample.csv", csv, "text/csv")})
    assert response.status_code == 200, response.text
    assert response.json()["inserted"] == 3
    assert client.post("/api/ingest", files={"file": ("sample.csv", csv, "text/csv")}).json()["inserted"] == 0
    run = client.post("/api/analyze")
    assert run.status_code == 200, run.text
    assert run.json()["documents"] == 3
    assert run.json()["vectors_available"] == 3
    assert len(client.get("/api/documents").json()) == 3
    assert isinstance(client.get("/api/signals").json()["items"], list)
    assert "nodes" in client.get("/api/graph").json()
    assert len(client.get("/api/runs").json()) == 1
    assert client.get("/api/solutions").status_code == 200
    assert not store.list_artifacts("solution_builds")
    source = client.post("/api/sources", json={"url": "https://example.org/feed.xml", "name": "Example feed", "interval_seconds": 900})
    assert source.status_code == 200
    assert len(client.get("/api/sources").json()) == 1
    assert client.delete(f"/api/sources/{source.json()['id']}").status_code == 200
    assert client.get("/api/sources").json() == []
    store.close()
    assert len(Store(tmp_path / "integration.sqlite3").list_documents()) == 3


def test_forge_requires_explicit_approval(tmp_path, monkeypatch):
    store = Store(tmp_path / "approval.sqlite3")
    monkeypatch.setattr(api, "get_store", lambda: store)
    client = TestClient(api.app)
    proposal = {"id": "sol_review", "opportunity_id": "opp_review",
                "title": "Evidence tracker: quantum with solar"}
    store.add_artifact("solutions", {"items": [proposal]})
    store.add_artifact("opportunities", {"items": [{"id": "opp_review", "status": "supported"}]})
    assert client.get("/api/solutions").json()["items"][0]["builds"] == []
    assert client.post("/api/solutions/unknown/approve").status_code == 404
    store.add_document({"source": "a", "title": "quantum", "text": "quantum", "content_hash": "a"})
    store.add_document({"source": "b", "title": "solar", "text": "solar", "content_hash": "b"})
    result = client.post("/api/solutions/sol_review/approve")
    assert result.status_code == 200, result.text
    assert result.json()["execution"]["status"] == "executed"
    assert len(store.list_artifacts("solution_builds")) == 1
    assert [event["action"] for event in store.list_audit()][:2] == ["solution_executed", "solution_approved"]
