import asyncio
import base64
import io
import zipfile

import httpx
import pytest
from neotrix import api
from neotrix.forge_apps import (
    WorkflowSpec,
    compose_workflow,
    execute_workflow,
    generate_workflow,
)
from neotrix.storage import Store
from fastapi import HTTPException


@pytest.mark.parametrize("title,rows,expected", [
    ("Trend forecast", [{"month": i, "count": 2 + i % 3 + i // 4} for i in range(12)], "forecast"),
    ("Anomaly screening", [{"x": i, "y": i % 3} for i in range(12)] + [{"x": 100, "y": 100}], "anomaly"),
    ("Resource optimization", [{"cost": 10 - i, "impact": 2 * i} for i in range(8)], "optimize"),
])
def test_generated_application_reexecutes_new_inputs(title, rows, expected):
    spec = generate_workflow({"id": title, "title": title}, rows)
    assert spec.nodes[2].op == expected
    first = execute_workflow(spec, rows)
    second = execute_workflow(spec, list(reversed(rows)))
    assert first["status"] == second["status"] == "executed"
    assert first["nodes"][2]["result"]
    assert second["input_profile"]["rows"] == len(rows)


@pytest.mark.parametrize("title,rows,expected", [
    ("Classify churn", [{"usage": i, "churn": i % 2} for i in range(18)], "classification"),
    ("Segment cohorts", [{"x": i, "y": i % 3} for i in range(12)], "clustering"),
    ("Compare groups", [{"group": "A" if i < 6 else "B", "value": i + 1} for i in range(12)], "hypothesis_test"),
    ("Efficiency ratio", [{"input": i + 1, "output": 2 * i + 1} for i in range(10)], "feature_ratio"),
    ("Uncertainty simulation", [{"value": i + 1} for i in range(10)], "simulation"),
])
def test_five_additional_generated_applications(title, rows, expected):
    spec = generate_workflow({"title": title}, rows)
    assert spec.nodes[2].op == expected
    assert spec.nodes[-2].op == "visualize"
    first = execute_workflow(spec, rows)
    new_rows = list(reversed(rows))
    second = execute_workflow(spec, new_rows)
    assert first["nodes"][2]["status"] == second["nodes"][2]["status"] == "completed"
    assert first["table"] and second["table"]


def test_composer_labels_local_mode_without_credentials(monkeypatch):
    monkeypatch.setattr("neotrix.forge_apps.is_configured", lambda: False)
    spec, mode = compose_workflow({"title": "Anomaly screening"}, [{"x": i} for i in range(8)])
    assert mode == "deterministic"
    assert spec.nodes[2].op == "anomaly"


def test_dag_validation_and_approval_history(tmp_path, monkeypatch):
    monkeypatch.setattr("neotrix.forge_apps.is_configured", lambda: False)
    with pytest.raises(ValueError, match="cycle"):
        WorkflowSpec.model_validate({"title": "Bad graph", "input_columns": ["x"], "nodes": [
            {"id": "data", "op": "input"},
            {"id": "a", "op": "report", "depends_on": ["b"]},
            {"id": "b", "op": "report", "depends_on": ["a"]}]})
    store = Store(tmp_path / "apps.sqlite3")
    monkeypatch.setattr(api, "get_store", lambda: store)
    rows = [{"cost": 10 - i, "impact": 2 * i} for i in range(8)]
    proposal = api.generate_app(api.ForgeGenerateRequest(opportunity={"title": "Resource optimization"}, rows=rows))
    assert store.list_artifacts("forge_app_runs") == []
    with pytest.raises(HTTPException, match="Approve"):
        api.execute_app(proposal["id"], rows)
    first = api.approve_app(proposal["id"], rows)
    second = api.execute_app(proposal["id"], list(reversed(rows)))
    assert first["id"] != second["id"]
    assert len(api.app_history(proposal["id"])) == 2
    assert api.app_versions(proposal["id"])[0]["status"] == "approved"
    revised = api.version_app(proposal["id"], WorkflowSpec.model_validate(proposal["spec"]))
    assert revised["version"] == 2 and revised["status"] == "awaiting_approval"
    assert [item["version"] for item in api.app_versions(proposal["id"])] == [2, 1]
    with pytest.raises(HTTPException, match="Approve"):
        api.export_app(proposal["id"])
    api.approve_app(proposal["id"], rows)
    package = api.export_app(proposal["id"])
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(package["base64"]))) as archive:
        assert {"workflow.json", "run.py", "README.txt"} <= set(archive.namelist())


def test_forge_http_integration_with_explicit_lifespan(tmp_path, monkeypatch):
    monkeypatch.setattr("neotrix.forge_apps.is_configured", lambda: False)
    store = Store(tmp_path / "http.sqlite3")
    monkeypatch.setattr(api, "get_store", lambda: store)

    async def exercise():
        async with api.app.router.lifespan_context(api.app):
            transport = httpx.ASGITransport(app=api.app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                rows = [{"cost": 10 - i, "impact": 2 * i} for i in range(8)]
                created = await client.post("/api/forge/apps/generate", json={
                    "opportunity": {"title": "Resource optimization"}, "rows": rows})
                assert created.status_code == 200, created.text
                app_id = created.json()["id"]
                assert (await client.post(f"/api/forge/apps/{app_id}/execute", json=rows)).status_code == 409
                approved = await client.post(f"/api/forge/apps/{app_id}/approve", json=rows)
                assert approved.status_code == 200, approved.text
                rerun = await client.post(f"/api/forge/apps/{app_id}/execute", json=list(reversed(rows)))
                assert rerun.status_code == 200, rerun.text
                history = await client.get(f"/api/forge/apps/{app_id}/history")
                assert len(history.json()) == 2
                assert (await client.get(f"/api/forge/apps/{app_id}/export")).status_code == 200

    asyncio.run(asyncio.wait_for(exercise(), timeout=20))
    store.close()


def test_predictive_comparison_and_linear_shap():
    spec = WorkflowSpec.model_validate({"title": "Predict demand", "input_columns": ["x", "y"], "nodes": [
        {"id": "data", "op": "input"},
        {"id": "model", "op": "regression", "depends_on": ["data"],
         "config": {"features": ["x"], "target": "y", "tune": True}}]})
    result = execute_workflow(spec, [{"x": i, "y": 2 * i + 1} for i in range(18)])
    model = result["nodes"][1]["result"]
    assert len(model["experiments"]) == 3
    assert model["tuning"]["trials"] == 8
    assert model["selected"]["score"] < 1
    assert model["explanation"]["method"].startswith("exact linear SHAP")


def test_join_and_statistical_operator_share_dag_engine():
    spec = WorkflowSpec.model_validate({"title": "Group comparison", "input_columns": ["group", "x"], "nodes": [
        {"id": "data", "op": "input"},
        {"id": "left", "op": "filter", "depends_on": ["data"],
         "config": {"column": "x", "comparator": "ge", "value": 0}},
        {"id": "right", "op": "aggregate", "depends_on": ["data"],
         "config": {"column": "x", "by": ["group"]}},
        {"id": "joined", "op": "join", "depends_on": ["left", "right"], "config": {"on": "group"}},
        {"id": "test", "op": "hypothesis_test", "depends_on": ["joined"],
         "config": {"column": "x", "group": "group"}}]})
    rows = [{"group": "A" if i < 5 else "B", "x": i} for i in range(10)]
    result = execute_workflow(spec, rows)
    assert result["nodes"][-1]["result"]["p_value"] < .05
    assert result["table"]
