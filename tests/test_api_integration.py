import sqlite3
import time
from hashlib import sha256
from pathlib import Path

import numpy as np

from neotrix import api, dense_memory, orchestrator
from neotrix.orchestrator import run_analysis
from neotrix.perception import ingest_bytes
from neotrix.storage import Store
from fastapi.testclient import TestClient


class _PipelineEncoder:
    """Small deterministic encoder keeps full-mode integration tests offline."""
    def get_embedding_dimension(self):
        return 3

    def encode(self, texts, **_):
        vectors=[]
        for text in texts:
            digest=sha256(text.encode()).digest()
            vector=np.asarray([digest[0]+1,digest[1]+1,digest[2]+1],dtype=np.float32)
            vectors.append(vector/np.linalg.norm(vector))
        return np.asarray(vectors)


def test_ingest_analyze_and_read_back(tmp_path, monkeypatch):
    monkeypatch.setenv("NEOTRIX_LIGHTWEIGHT", "false")
    monkeypatch.setenv("NEOTRIX_QDRANT_PATH", str(tmp_path / "qdrant"))
    monkeypatch.setattr(dense_memory, "_encoder", _PipelineEncoder)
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
    dataset = response.json()["dataset"]
    assert dataset["record_count"] == 3
    assert client.get("/api/datasets").json()[0]["id"] == dataset["id"]
    preview = client.get(f"/api/datasets/{dataset['id']}")
    assert preview.status_code == 200 and len(preview.json()["preview"]) == 3
    assert "published_at" in preview.json()["schema"]
    run = client.post("/api/analyze")
    assert run.status_code == 200, run.text
    assert run.json()["documents"] == 3
    assert run.json()["profile"] == "full"
    assert run.json()["vectors_indexed"] == 3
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
    assert client.delete(f"/api/datasets/{dataset['id']}").status_code == 400
    assert client.delete(f"/api/datasets/{dataset['id']}?confirm=true").status_code == 200
    assert client.get("/api/datasets").json() == []


def test_dataset_hash_keeps_distinct_rows_with_shared_text(tmp_path):
    from neotrix.perception import ingest_bytes

    store = Store(tmp_path / "row-identity.sqlite3")
    dataset = store.add_dataset("events.csv", "events.csv", 0, 0)
    rows = ("title,text,region,magnitude,published_at\n"
            "Earthquake,Regional event,North Basin,2.1,2024-01-01\n"
            "Earthquake,Regional event,South Coast,4.7,2024-01-01\n")
    docs = ingest_bytes(store, "events.csv", rows.encode(), dataset_id=dataset["id"])
    assert len(docs) == 2
    assert sum(doc["inserted"] for doc in docs) == 2
    repeated = ingest_bytes(store, "events.csv", rows.encode(), dataset_id=dataset["id"])
    assert sum(doc["inserted"] for doc in repeated) == 0
    store.close()


def test_delete_dataset_cleans_derived_intelligence_and_preserves_other_dataset(tmp_path, monkeypatch):
    store = Store(tmp_path / "delete-derived.sqlite3")
    monkeypatch.setattr(api, "get_store", lambda: store)
    client = TestClient(api.app)
    assert client.get("/api/signals").json() == {"items": []}
    assert client.get("/api/forecasts").json() == {"items": []}
    assert client.get("/api/opportunities").json() == {"items": []}
    assert client.get("/api/clusters").json() == {"items": []}
    assert client.get("/api/graph").json() == {"nodes": [], "edges": []}
    assert client.get("/api/runs").json() == []
    first = store.add_dataset("first.csv", "first.csv", 0, 0)
    second = store.add_dataset("second.csv", "second.csv", 0, 0)
    for dataset, suffix in ((first, "A"), (second, "B")):
        ingest_bytes(store, f"{suffix}.csv",
                     f"title,text\n{suffix} Alpha,Quantum {suffix} battery consortium\n"
                     f"{suffix} Beta,Quantum {suffix} battery trial\n".encode(),
                     dataset_id=dataset["id"])
        run_analysis(store, dataset_id=dataset["id"])
    # Global snapshot has evidence from both sources, as can occur after an all-data run.
    run_analysis(store)
    response = client.delete(f"/api/datasets/{first['id']}?confirm=true")
    assert response.status_code == 200, response.text
    assert store.count_documents(first["id"]) == 0
    assert store.count_documents(second["id"]) == 2
    assert store.list_artifacts("signals", dataset_id=first["id"]) == []
    global_signals = api.signals()["items"]
    remaining_ids = {d["id"] for d in store.list_documents(dataset_id=second["id"])}
    assert all(set(item.get("evidence_ids", [])) <= remaining_ids for item in global_signals)
    assert all(item.get("dataset_id") != first["id"] for item in store.list_artifacts("signals", 100))
    assert api.datasets()[0]["id"] == second["id"]
    store.delete_dataset(second["id"])
    assert client.get("/api/signals").json() == {"items": []}
    assert client.get("/api/forecasts").json() == {"items": []}
    assert client.get("/api/opportunities").json() == {"items": []}
    assert client.get("/api/graph").json() == {"nodes": [], "edges": []}
    assert client.get("/api/runs").json() == []
    store.close()


def test_clear_run_history_keeps_audit_and_solution_artifacts(tmp_path, monkeypatch):
    store = Store(tmp_path / "clear-runs.sqlite3")
    monkeypatch.setattr(api, "get_store", lambda: store)
    store.add_artifact("runs", {"id": "old-run"})
    store.add_artifact("solutions", {"items": [{"id": "approved"}]})
    store.audit("analysis_completed", {"id": "old-run"})
    response = TestClient(api.app).delete("/api/runs")
    assert response.status_code == 200
    assert response.json() == {"cleared": 1}
    assert api.runs() == []
    assert store.list_artifacts("solutions")
    assert store.list_audit()
    store.close()


def test_clear_engineering_history_clears_jobs_runs_and_audit_but_keeps_active_jobs(tmp_path, monkeypatch):
    store = Store(tmp_path / "clear-engineering.sqlite3")
    monkeypatch.setattr(api, "get_store", lambda: store)
    store.add_artifact("runs", {"id": "old-run"})
    store.audit("old-event", {})
    active = store.create_job("analysis")
    completed = store.create_job("analysis")
    store.update_job(completed["id"], status="completed")
    response = TestClient(api.app).delete("/api/engineering/history")
    assert response.status_code == 200
    assert response.json() == {"jobs": 1, "runs": 1, "audit": 1}
    assert [job["id"] for job in store.list_jobs()] == [active["id"]]
    assert store.list_artifacts("runs") == []
    assert store.list_audit() == []
    store.close()


def test_synthetic_earthquake_fixture_retains_every_distinct_row(tmp_path):
    from neotrix.perception import ingest_bytes

    fixture = Path(__file__).resolve().parents[1] / "TEST_DATA" / "earthquakes_8394.csv"
    store = Store(tmp_path / "large-fixture.sqlite3")
    dataset = store.add_dataset("earthquakes_8394.csv", "earthquakes_8394.csv", 0, fixture.stat().st_size)
    docs = ingest_bytes(store, fixture.name, fixture.read_bytes(), dataset_id=dataset["id"])
    assert len(docs) == 8394
    assert sum(doc["inserted"] for doc in docs) == 8394
    store.close()


def test_complete_intelligence_cycle_on_20_record_fixture(tmp_path, monkeypatch):
    monkeypatch.setenv("NEOTRIX_LIGHTWEIGHT", "false")
    monkeypatch.setenv("NEOTRIX_QDRANT_PATH", str(tmp_path / "qdrant"))
    monkeypatch.setattr(dense_memory, "_encoder", _PipelineEncoder)
    fixture = Path(__file__).resolve().parents[1] / "TEST_DATA" / "earthquakes_20.csv"
    store = Store(tmp_path / "pipeline-20.sqlite3")
    dataset = store.add_dataset(fixture.name, fixture.name, 0, fixture.stat().st_size)
    ingest_bytes(store, fixture.name, fixture.read_bytes(), dataset_id=dataset["id"])
    run = run_analysis(store, dataset_id=dataset["id"])
    assert run["profile"] == "full"
    assert run["vectors_indexed"] == 20
    assert run["documents"] == 20
    assert run["vectors_available"] == 20
    assert run["nodes"] > 0
    assert store.list_artifacts("runs", dataset_id=dataset["id"])[0]["payload"]["id"] == run["id"]
    store.close()


def test_lightweight_analysis_skips_vector_index_and_embedding_pipeline(tmp_path, monkeypatch):
    monkeypatch.setenv("NEOTRIX_LIGHTWEIGHT", "true")
    monkeypatch.setattr(orchestrator, "DenseMemory", lambda *_args, **_kwargs: (_ for _ in ()).throw(
        AssertionError("lightweight mode must not initialize Qdrant or an embedding model")))
    store = Store(tmp_path / "lightweight.sqlite3")
    dataset = store.add_dataset("light.csv", "light.csv", 0, 0)
    ingest_bytes(store, "light.csv", b"title,text\nOne,Observed pattern\nTwo,Observed pattern\n",
                 dataset_id=dataset["id"])
    run = run_analysis(store, dataset_id=dataset["id"])
    assert run["profile"] == "lightweight"
    assert run["vectors_indexed"] == 0
    assert run["vectors_available"] == 0
    assert run["signals"] > 0
    store.close()


def test_malformed_csv_is_rejected_and_dead_lettered(tmp_path, monkeypatch):
    store = Store(tmp_path / "malformed.sqlite3")
    monkeypatch.setattr(api, "get_store", lambda: store)
    client = TestClient(api.app)
    payload = (Path(__file__).resolve().parents[1] / "TEST_DATA" / "malformed_data.csv").read_bytes()
    response = client.post("/api/ingest", files={"file": ("malformed_data.csv", payload, "text/csv")})
    assert response.status_code == 400
    assert store.conn.execute("SELECT COUNT(*) FROM dead_letters").fetchone()[0] == 1
    store.close()


def test_failed_job_can_be_retried(tmp_path, monkeypatch):
    store = Store(tmp_path / "retry.sqlite3")
    monkeypatch.setattr(api, "get_store", lambda: store)
    failed = store.create_job("analysis")
    store.update_job(failed["id"], status="failed", error="fixture failure")
    response = TestClient(api.app).post(f"/api/jobs/{failed['id']}/retry")
    assert response.status_code == 200, response.text
    retried = response.json()
    assert retried["id"] != failed["id"]
    assert retried["status"] in {"queued", "running", "completed"}
    for _ in range(600):
        if store.get_job(retried["id"])["status"] == "completed":
            break
        time.sleep(.05)
    assert store.get_job(retried["id"])["status"] == "completed"
    store.close()


def test_existing_database_schema_migrates_without_breaking_writes(tmp_path):
    path = tmp_path / "legacy.sqlite3"
    connection = sqlite3.connect(path)
    connection.executescript("""
        CREATE TABLE raw_records (id TEXT PRIMARY KEY, source TEXT NOT NULL, content_hash TEXT NOT NULL, payload BLOB NOT NULL, ingested_at TEXT NOT NULL, UNIQUE(source, content_hash));
        CREATE TABLE documents (id TEXT PRIMARY KEY, source TEXT NOT NULL, title TEXT NOT NULL, text TEXT NOT NULL, published_at TEXT, observed_at TEXT NOT NULL, ingested_at TEXT NOT NULL, content_hash TEXT NOT NULL, metadata TEXT NOT NULL, UNIQUE(source, content_hash));
        CREATE TABLE artifacts (id TEXT PRIMARY KEY, kind TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE audit (id TEXT PRIMARY KEY, action TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE jobs (id TEXT PRIMARY KEY, kind TEXT NOT NULL, status TEXT NOT NULL, progress TEXT NOT NULL, result TEXT, error TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
    """)
    connection.commit()
    connection.close()
    store = Store(path)
    dataset = store.add_dataset("legacy.csv", "legacy.csv", 0, 0)
    assert store.add_raw("legacy.csv", "raw-hash", b"payload", dataset["id"])
    document = store.add_document({"dataset_id": dataset["id"], "source": "legacy.csv", "title": "Legacy", "text": "record", "content_hash": "doc-hash"})
    store.add_artifact("runs", {"items": []}, dataset["id"])
    store.audit("migrated", {"document_id": document["id"]}, dataset["id"])
    job = store.create_job("analysis", dataset["id"])
    assert store.count_documents(dataset["id"]) == 1
    assert job["dataset_id"] == dataset["id"]
    assert store.list_artifacts("runs", dataset_id=dataset["id"])
    assert store.list_audit(dataset_id=dataset["id"])[0]["action"] == "migrated"
    store.close()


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
