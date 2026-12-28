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
    assert len(client.get("/api/documents").json()) == 3
    assert isinstance(client.get("/api/signals").json()["items"], list)
    assert "nodes" in client.get("/api/graph").json()
    assert len(client.get("/api/runs").json()) == 1
    source = client.post("/api/sources", json={"url": "https://example.org/feed.xml", "name": "Example feed", "interval_seconds": 900})
    assert source.status_code == 200
    assert len(client.get("/api/sources").json()) == 1
    assert client.delete(f"/api/sources/{source.json()['id']}").status_code == 200
    assert client.get("/api/sources").json() == []
    store.close()
    assert len(Store(tmp_path / "integration.sqlite3").list_documents()) == 3
